"""Build private Android emulator bindings from verified wheels and the stock proto."""
import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys

PROTO_SHA = "9a4b0f704b0d4cdda652f89fbd50bb3d54da3d46ec8efe6e8b2a2a135ef10e69"
WHEELS = {
    "grpcio-1.86.0-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.whl":
        "89c611fed8c28cc7963d92ce5364f4f380c8928186db90b636046aa52944cd5c",
    "grpcio_tools-1.86.0-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.whl":
        "37e49e2de6ef9e21e6383894c794f6882a8c40b1b2bea829e8c6435f9eb8fa53",
    "protobuf-7.36.2-cp310-abi3-manylinux2014_x86_64.whl":
        "89f23aa53c24553a2416fd4fd1ec06f74fa42b14b546d8883128813f775bbfd2",
    "typing_extensions-4.15.0-py3-none-any.whl":
        "f0fa19c6845758ab08074a0cfa8b7aecb71c999ca73d62883bc25cc018c4e548",
    "pillow-13.0.0-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl":
        "42d63be3af4f9b951b199b0a9d23365d37ab14687e6d77b74940432c8515c4ca",
}
BINDINGS = {
    "emulator_controller_pb2.py": "aed7657fb475b65cc906badfbffd8aa8f3123394ddaf347a57d0d41c8e9075ac",
    "emulator_controller_pb2_grpc.py": "7ea6d8bdaa5afa7e3d4e8fca734e0f6ef6b5c7090ed79a662a36cc7a584737d8",
}
METHOD = "/android.emulation.control.EmulatorController/streamScreenshot"


def check_file(path, expected):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Expected a regular file: {path.name}")
    with path.open("rb") as candidate:
        digest = file_digest(candidate, "sha256").hexdigest()
    if digest != expected:
        raise ValueError(f"Digest mismatch: {path.name}")


def verify_descriptor(modules):
    from PIL import Image
    import grpc
    import google.protobuf
    from aemu.proto import emulator_controller_pb2 as proto
    from aemu.proto.emulator_controller_pb2_grpc import EmulatorControllerStub
    from inline_png import request as png_request

    versions = (Image.__version__, grpc.__version__, google.protobuf.__version__)
    if versions != ("13.0.0", "1.86.0", "7.36.2") or not all(
        Path(module.__file__).resolve().is_relative_to(modules)
        for module in (Image, grpc, google.protobuf)
    ):
        raise ValueError("Unexpected private Python dependency sources")

    class OfflineChannel:
        route = None

        def __getattr__(self, name):
            def register(route, **options):
                if route == METHOD:
                    if name != "unary_stream" or options["request_serializer"] is not proto.ImageFormat.SerializeToString:
                        raise ValueError("Unexpected transport stub")
                    self.route = route
            return register

    method = proto.DESCRIPTOR.services_by_name["EmulatorController"].methods_by_name["streamScreenshot"]
    channel = OfflineChannel()
    EmulatorControllerStub(channel)
    request = proto.ImageFormat(format=proto.ImageFormat.RGB888, display=0)
    if (channel.route != METHOD or not method.server_streaming or method.client_streaming
            or method.input_type != proto.ImageFormat.DESCRIPTOR or method.output_type != proto.Image.DESCRIPTOR
            or request.HasField("transport") or request.SerializeToString() != b"\x08\x02"):
        raise ValueError("Unexpected primary inline RGB888 descriptor")
    png_request(proto.ImageFormat)


def prepare(args):
    if sys.version_info[:2] != (3, 12) or platform.system() != "Linux" or platform.machine() != "x86_64":
        raise ValueError("Use the hosted CPython 3.12 Linux x86_64 toolchain")
    check_file(args.proto, PROTO_SHA)
    wheels = [args.wheelhouse / name for name in WHEELS]
    for wheel in wheels:
        check_file(wheel, WHEELS[wheel.name])
    root = args.output.resolve()
    if root != args.output or args.output.exists():
        raise ValueError("Output must be a fresh isolated absolute directory")

    root.mkdir(mode=0o700)
    modules = root / "modules"
    bindings = root / "bindings"
    package = bindings / "aemu" / "proto"
    package.mkdir(parents=True)
    copied = package / "emulator_controller.proto"
    shutil.copyfile(args.proto, copied)
    check_file(copied, PROTO_SHA)
    subprocess.run([
        sys.executable, "-m", "pip", "--isolated", "--disable-pip-version-check", "--no-cache-dir",
        "install", "--no-index", "--no-deps", "--target", str(modules), *map(str, wheels),
    ], check=True, timeout=40)
    command_env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, (modules, bindings))))
    subprocess.run([
        sys.executable, "-sB", "-m", "grpc_tools.protoc", "--python_out=.", "--grpc_python_out=.",
        "-I", ".", "-I", str(modules / "grpc_tools" / "_proto"), "aemu/proto/emulator_controller.proto",
    ], cwd=bindings, env=command_env, check=True, timeout=15)
    for name, digest in BINDINGS.items():
        check_file(package / name, digest)
    subprocess.run([sys.executable, "-sB", str(Path(__file__).resolve()), "--verify-descriptor", str(modules)],
                   cwd=root, env=command_env, check=True, timeout=15)
    (root / "bindings-proof.json").write_text(json.dumps({
        "method": METHOD, "checked_inline_requests": {"rgb888": "0802", "png": ""},
        "proto_sha256": PROTO_SHA, "wheel_sha256": WHEELS, "bindings_sha256": BINDINGS,
        "live_stream_verified": False,
    }, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--verify-descriptor":
        verify_descriptor(Path(sys.argv[2]).resolve())
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--proto", type=Path, required=True)
        parser.add_argument("--wheelhouse", type=Path, required=True)
        parser.add_argument("--output", type=Path, required=True)
        prepare(parser.parse_args())
