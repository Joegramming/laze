const KEY = "laze-skip";

/** How many seconds the skip buttons move. The laptop accepts no other lengths. */
export type Skip = 5 | 10;

export const savedSkip = (): Skip => localStorage.getItem(KEY) === "10" ? 10 : 5;
export const saveSkip = (skip: Skip) => localStorage.setItem(KEY, String(skip));
