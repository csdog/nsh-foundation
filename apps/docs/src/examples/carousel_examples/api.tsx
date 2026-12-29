import { View, Text, signal } from "nsh";
import {
  Carousel,
  CarouselContent,
  CarouselItem,
  CarouselNext,
  CarouselPrevious,
} from "nsh/base";

export function Example() {
  const index = signal(0);
  return (
    <View class="gap-3 w-full max-w-96">
      <Carousel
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
      <Text>Slide {index() + 1} of 5</Text>
    </View>
  );
}
