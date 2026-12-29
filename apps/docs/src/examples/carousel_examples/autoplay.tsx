import { View, Text, signal, effect, reduceMotion } from "nsh";
import { Button } from "nsh-foundation/native";
import {
  Carousel,
  CarouselContent,
  CarouselItem,
  CarouselNext,
  CarouselPrevious,
} from "nsh/base";

export function Example() {
  const index = signal(0);
  const paused = signal(false);
  const hovering = signal(false);
  const focused = signal(false);
  const dragging = signal(false);
  effect(() => {
    if (reduceMotion() || paused() || hovering() || focused() || dragging())
      return;
    const next = (index() + 1) % 5;
    const timer = setTimeout(() => index.set(next), 2500);
    return () => clearTimeout(timer);
  });
  return (
    <View class="gap-3 w-full max-w-96">
      <View
        onMouseEnter={() => hovering.set(true)}
        onMouseLeave={() => hovering.set(false)}
      >
        <Carousel
          onFocus={() => focused.set(true)}
          onBlur={() => focused.set(false)}
          onDragStart={() => dragging.set(true)}
          onDragEnd={() => dragging.set(false)}
          class="w-full h-48"
          index={index()}
          onChange={({ index: next }) => index.set(next)}
        >
          <CarouselContent class="w-full h-40">
            {[1, 2, 3, 4, 5].map((n) => (
              <CarouselItem class="w-full shrink-0 p-1">
                <View class="h-36 rounded-xl border border-border justify-center items-center">
                  <Text class="text-2xl">{n}</Text>
                </View>
              </CarouselItem>
            ))}
          </CarouselContent>
          <View class="flex-row items-center gap-2">
            <CarouselPrevious>
              <Text>Previous</Text>
            </CarouselPrevious>
            <CarouselNext>
              <Text>Next</Text>
            </CarouselNext>
          </View>
        </Carousel>
      </View>
      <Text class="text-sm text-muted-foreground">{`Slide ${index() + 1} of 5`}</Text>
      <Button disabled={reduceMotion()} onPress={() => paused.set(!paused())}>
        <Text>
          {reduceMotion() ? "Reduced motion" : paused() ? "Play" : "Pause"}
        </Text>
      </Button>
    </View>
  );
}
