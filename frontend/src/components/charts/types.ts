export interface Series {
  key: string;
  label: string;
  colorToken: string;
}

export type Row = { t: string } & Record<string, number | null | string>;
