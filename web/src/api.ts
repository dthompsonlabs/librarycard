import { call, send } from "./http";

export interface Collection { id: string; name: string; about: string; documents: number }
export interface Doc { id: string; name: string; kind: string; collection_id: string; version: number; added_at: string; size: number; passages: number }
export interface Read { at: string; example: number; name: string; document_id: string | null; id: number }
export interface Card { id: string; name: string; can_suggest: boolean; created_at: string; revoked_at: string | null; collections: string[]; reads: Read[] }
export interface Hit {
  source_id: string; document_id: string; document: string; collection: string; version: number; page: number | null;
  heading: string; start: number; stop: number; text: string; matched: string[];
}
export interface Found { hits: Hit[]; reason: string; notice: string; method: string }
export interface DocText {
  id: string; name: string; kind: string; collection: string; version: number; latest: number; current: boolean; text: string; breaks: number[]; added_at: string;
}
export interface Suggestion { id: string; card: string; collection: string; title: string; text: string; status: "waiting" | "accepted" | "refused"; created_at: string }
export interface Entry {
  id: number; at: string; card_name: string; action: string; detail: string; outcome: "read" | "nothing" | "refused" | "saved";
  example: number; sources: { document_id: string | null; name: string }[];
}
export interface Meaning {
  choice: { place: string; model: string } | null; total: number; ready: number; problem: string;
  servers: { id: "lmstudio" | "ollama"; name: string; ready: boolean; embedding: string[] }[];
}

export const api = {
  library: () => call<{ collections: Collection[]; documents: Doc[] }>("/library"),
  addCollection: (body: { name: string; about: string }) => send<{ id: string }>("/collections", body),
  removeCollection: (id: string) => send(`/collections/${id}`, undefined, "DELETE"),
  addFile: (id: string, body: { name: string; content: string }) => send<{ id: string; version: number; result: string }>(`/collections/${id}/files`, body),
  document: (id: string, version: string | null) => call<DocText>(`/documents/${encodeURIComponent(id)}${version ? `?version=${encodeURIComponent(version)}` : ""}`),
  removeDocument: (id: string) => send(`/documents/${id}`, undefined, "DELETE"),
  search: (query: string, as_cards: (string | null)[]) => send<Found[]>("/search", { query, as_cards }),
  cards: () => call<{ cards: Card[]; data_dir: string }>("/cards"),
  addCard: (body: { name: string; collections: string[]; can_suggest: boolean }) => send<{ id: string; token: string }>("/cards", body),
  changeCard: (id: string, body: { collections: string[]; can_suggest: boolean }) => send(`/cards/${id}`, body, "PUT"),
  revokeCard: (id: string) => send(`/cards/${id}`, undefined, "DELETE"),
  suggestions: () => call<Suggestion[]>("/suggestions"),
  decide: (id: string, body: { accept: boolean; title: string; text: string }) => send(`/suggestions/${id}`, body),
  activity: () => call<Entry[]>("/activity"),
  meaning: () => call<Meaning>("/meaning"),
  setMeaning: (body: { place: string | null; model: string }) => send("/meaning", body, "PUT"),
};
