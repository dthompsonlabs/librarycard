import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router";
import type { Found, Hit } from "../api";
import { api } from "../api";
import { Loading, Page, plural, Problem } from "../ui";

const TRY = ["What margin do we aim for on bathrooms?", "What gloves should the crew wear at Alder Street?", "When can Stoneway measure the counters?"];
/** Hides Markdown marks when showing a passage. The saved text and its position don't change. */
const tidy = (text: string) => text.replace(/^#{1,6} .*\n+/, "").replace(/\*\*/g, "").replace(/^\|[-| ]+\|\n/m, "");
const escape = (word: string) => word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

export function Marked({ text, words }: { text: string; words: string[] }) {
  if (words.length === 0) return text;
  const known = new Set(words);
  const parts = text.split(new RegExp(`(?<![\\p{L}\\p{N}])(${words.map(escape).join("|")})(?![\\p{L}\\p{N}])`, "gu"));
  return parts.map((part, index) => (known.has(part) ? <mark key={index}>{part}</mark> : part));
}

const Result = ({ hit }: { hit: Hit }) => (
  <li>
    <p className="hit-name">
      <Link to={`/library/${hit.document_id}?version=${hit.version}&start=${hit.start}&stop=${hit.stop}`}>{hit.document}</Link>
      {hit.heading && <span className="small">{hit.heading}</span>}
      <span className="muted small">{hit.collection}{hit.page ? `, page ${hit.page}` : ""}</span>
    </p>
    <blockquote><Marked text={tidy(hit.text)} words={hit.matched} /></blockquote>
  </li>
);

const Column = ({ name, found, scoped }: { name: string; found: Found; scoped?: boolean }) => (
  <section aria-label={`Results for ${name}`}>
    <h2>{name}</h2>
    <p className="muted">{found.hits.length ? `${plural(found.hits.length, "passage")}, best first` : found.reason}</p>
    {found.notice && <p className="notice" role="status">{found.notice}</p>}
    {found.hits.length > 0 && <ol className="hits">{found.hits.map((hit) => <Result key={hit.source_id} hit={hit} />)}</ol>}
    {found.hits.length === 0 && scoped && <div className="blank">The assistant isn't told whether anything was hidden.</div>}
  </section>
);

export function Search() {
  const [params, setParams] = useSearchParams();
  const query = params.get("q") ?? "";
  const [text, setText] = useState(query);
  useEffect(() => setText(query), [query]);
  const cards = useQuery({ queryKey: ["cards"], queryFn: api.cards });
  const working = cards.data?.cards.filter((card) => !card.revoked_at) ?? [];
  const as = params.get("as") ?? working[0]?.id ?? "";
  const card = working.find((item) => item.id === as);
  const people = card ? [null, card.id] : [null];
  const found = useQuery({ queryKey: ["search", query, ...people], queryFn: () => api.search(query, people), enabled: query !== "" && cards.isSuccess, gcTime: 0, staleTime: 0 });
  const go = (change: Record<string, string>) => setParams({ ...Object.fromEntries(params), ...change });

  return (
    <Page title="Search" lead="Ask once and see what you get beside what an assistant gets.">
      <form className="ask" role="search" onSubmit={(event) => { event.preventDefault(); if (text.trim()) go({ q: text.trim() }); }}>
        <label>Question<input value={text} onChange={(event) => setText(event.target.value)} maxLength={500} type="search" /></label>
        <label>
          Compare with
          <select value={card?.id ?? "none"} onChange={(event) => go({ as: event.target.value })}>
            {working.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            <option value="none">Nobody</option>
          </select>
        </label>
        <button className="primary">Search</button>
      </form>
      {!query && (
        <section className="block">
          <h2>Try one of these</h2>
          <ul className="try">{TRY.map((item) => <li key={item}><button type="button" onClick={() => go({ q: item })}>{item}</button></li>)}</ul>
        </section>
      )}
      {cards.error && <Problem error={cards.error} retry={() => cards.refetch()} />}
      {found.error && <Problem error={found.error} retry={() => found.refetch()} />}
      {found.isLoading && <Loading what="results" />}
      {found.data && (
        <div className="versus">
          {found.data[0] && <Column name="You" found={found.data[0]} />}
          {card && found.data[1] && <Column scoped name={card.name} found={found.data[1]} />}
        </div>
      )}
    </Page>
  );
}
