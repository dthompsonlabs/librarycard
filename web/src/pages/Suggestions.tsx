import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import type { Suggestion } from "../api";
import { api } from "../api";
import { Empty, Loading, Page, plural, Problem, Status, when } from "../ui";

function Review({ item }: { item: Suggestion }) {
  const client = useQueryClient();
  const [title, setTitle] = useState(item.title);
  const [text, setText] = useState(item.text);
  const decide = useMutation({ mutationFn: (accept: boolean) => api.decide(item.id, { accept, title, text }), onSuccess: () => client.invalidateQueries() });
  return (
    <li className="panel">
      <p><strong>{item.card}</strong> suggests a note for <strong>{item.collection}</strong><span className="muted"> on {when(item.created_at)}</span></p>
      <label>Title<input value={title} maxLength={100} onChange={(event) => setTitle(event.target.value)} /></label>
      <label>Note<textarea value={text} maxLength={5000} onChange={(event) => setText(event.target.value)} /></label>
      {decide.error && <Problem error={decide.error} />}
      <div className="actions">
        <button type="button" className="primary" disabled={decide.isPending || !title.trim() || !text.trim()} onClick={() => decide.mutate(true)}>Save to {item.collection}</button>
        <button type="button" disabled={decide.isPending} onClick={() => decide.mutate(false)}>Refuse</button>
      </div>
    </li>
  );
}

export function Suggestions() {
  const query = useQuery({ queryKey: ["suggestions"], queryFn: api.suggestions, refetchInterval: 5000 });
  if (query.error) return <Page title="Suggestions"><Problem error={query.error} retry={() => query.refetch()} /></Page>;
  if (!query.data) return <Page title="Suggestions"><Loading what="suggestions" /></Page>;
  const waiting = query.data.filter((item) => item.status === "waiting");
  const decided = query.data.filter((item) => item.status !== "waiting");
  return (
    <Page title={waiting.length ? `${plural(waiting.length, "note")} to review` : "Nothing to review"} lead="Assistants can suggest notes. Nothing is saved until you say so, and you can change the words first.">
      {waiting.length === 0 && <Empty title="You're up to date"><p>A card needs permission to suggest notes. You can give it on the card.</p></Empty>}
      <ul className="reviews">{waiting.map((item) => <Review key={item.id} item={item} />)}</ul>
      {decided.length > 0 && (
        <section className="block">
          <h2>Decided</h2>
          <ul className="rows">
            {decided.map((item) => <li key={item.id}>{item.title} <Status tone={item.status === "accepted" ? "good" : "muted"}>{item.status === "accepted" ? "Saved" : "Refused"}</Status></li>)}
          </ul>
        </section>
      )}
    </Page>
  );
}
