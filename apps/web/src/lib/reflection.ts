export function quoteMatches(text: string, quote: string): number[] {
  if (!quote) return [];
  const source = Array.from(text),
    wanted = Array.from(quote);
  const result: number[] = [];
  for (let index = 0; index <= source.length - wanted.length; index++)
    if (wanted.every((letter, offset) => source[index + offset] === letter))
      result.push(index);
  return result;
}
