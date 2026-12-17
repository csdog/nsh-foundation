// Native baseline tests explicitly mount a TSX entry. The gallery itself
// starts from the Rust root in nsh.json on every platform.
import { mount } from "nsh";
import { App } from "nsh-foundation/native";

mount(App);
