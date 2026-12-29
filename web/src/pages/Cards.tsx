import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { FormEvent } from "react";
import { useState } from "react";
import { Link } from "react-router";
import type { Card, Collection } from "../api";
import { api } from "../api";
import { Dialog, Empty, Loading, Page, plural, Problem } from "../ui";

const LINES = 5;
const stampDate = new Intl.DateTimeFormat("en-US", { month: "short", day: "2-digit" });
const WHEEL = "https://github.com/dthompsonlabs/librarycard/releases/download/v1.0.0/librarycard-1.0.0-py3-none-any.whl";

function PaperCard({ card, collections }: { card: Card; collections: Collection[] }) {
  const client = useQueryClient();
  const [confirming, setConfirming] = useState(false);
  const refresh = () => client.invalidateQueries({ queryKey: ["cards"] });
  const change = useMutation({
    scope: { id: card.id }, // one at a time, so the last click wins
    mutationFn: (body: { collections: string[]; can_suggest: boolean }) => api.changeCard(card.id, body),
    onSettled: refresh,
  });
  const revoke = useMutation({ mutationFn: () => api.revokeCard(card.id), onSettled: refresh });
  const cancelled = card.revoked_at !== null;
  const rules = change.isPending ? change.variables : card;
  const toggle = (id: string, on: boolean) =>
    change.mutate({ can_suggest: rules.can_suggest, collections: on ? [...rules.collections, id] : rules.collections.filter((item) => item !== id) });
  const examples = card.reads.some((read) => read.example);

  return (
    <li className={cancelled ? "paper cancelled" : "paper"}>
      <article aria-labelledby={`card-${card.id}`}>
        <header>
          <h2 id={`card-${card.id}`}>{card.name}</h2>
          {cancelled && <strong className="void">Cancelled</strong>}
        </header>
        {!cancelled && (
          <fieldset className="shelves">
            <legend>May read</legend>
            {collections.map((item) => (
              <label key={item.id} className="check">
                <input type="checkbox" checked={rules.collections.includes(item.id)} onChange={(event) => toggle(item.id, event.target.checked)} />
                {item.name}
              </label>
            ))}
            <label className="check may-suggest">
              <input type="checkbox" checked={rules.can_suggest} onChange={(event) => change.mutate({ collections: rules.collections, can_suggest: event.target.checked })} />
              May suggest notes for you to review
            </label>
          </fieldset>
        )}
        {change.error && <Problem error={change.error} />}
        <h3>{examples ? "Last read (examples)" : "Last read"}</h3>
        <ol className="lines">
          {card.reads.map((read) => (
            <li key={`${read.id}-${read.document_id ?? read.name}`}>
              <time className="stamp" dateTime={read.at}>{stampDate.format(new Date(read.at))}</time>
              {read.document_id ? <Link to={`/library/${read.document_id}`}>{read.name}</Link> : <span>{read.name}</span>}
            </li>
          ))}
          {card.reads.length === 0 && <li>Nothing yet</li>}
          {Array.from({ length: Math.max(0, LINES - Math.max(1, card.reads.length)) }, (_, index) => <li key={index} aria-hidden="true" />)}
        </ol>
        {!cancelled && (
          <footer>
            <Link className="button" to={`/search?as=${card.id}`}>Search as this card</Link>
            {confirming ? (
              <>
                <button type="button" className="danger" autoFocus disabled={revoke.isPending} onClick={() => revoke.mutate()}>Cancel it for good</button>
                <button type="button" className="quiet" onClick={() => setConfirming(false)}>Keep it</button>
              </>
            ) : (
              <button type="button" className="quiet" onClick={() => setConfirming(true)}>Cancel card</button>
            )}
          </footer>
        )}
        {revoke.error && <Problem error={revoke.error} />}
      </article>
    </li>
  );
}

function Setup({ token, folder }: { token: string; folder: string }) {
  const [copied, setCopied] = useState("");
  const config = JSON.stringify(
    { mcpServers: { librarycard: { command: "uvx", args: ["--from", WHEEL, "librarycard", "mcp"], env: { LIBRARYCARD_TOKEN: token, LIBRARYCARD_DATA_DIR: folder } } } },
    null,
    2,
  );
  return (
    <div className="form">
      <p>Add this to your assistant's MCP settings, then restart it. <strong>The token is shown only this once.</strong> Treat it like a password.</p>
      <pre tabIndex={0} aria-label="Settings to copy">{config}</pre>
      <div className="actions">
        <button
          type="button"
          className="primary"
          onClick={() => navigator.clipboard.writeText(config).then(() => setCopied("Copied."), () => setCopied("Copying was blocked. Select the text instead."))}
        >
          Copy settings
        </button>
        <span role="status">{copied}</span>
      </div>
      <p className="muted small">In Claude Desktop, open Settings, Developer, Edit Config. Other assistants that support MCP use the same details.</p>
    </div>
  );
}

function NewCard({ collections, folder, onClose }: { collections: Collection[]; folder: string; onClose: () => void }) {
  const client = useQueryClient();
  const [name, setName] = useState("");
  const [chosen, setChosen] = useState<string[]>([]);
  const [suggest, setSuggest] = useState(false);
  const make = useMutation({
    mutationFn: () => api.addCard({ name, collections: chosen, can_suggest: suggest }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["cards"] }),
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    make.mutate();
  };
  return (
    <Dialog title={make.data ? `Connect ${name}` : "New card"} onClose={onClose}>
      {make.data ? (
        <Setup token={make.data.token} folder={folder} />
      ) : (
        <form className="form" onSubmit={submit}>
          <label>
            Which assistant is it for?
            <input value={name} onChange={(event) => setName(event.target.value)} maxLength={80} required placeholder="Claude Desktop" />
          </label>
          <fieldset>
            <legend>What may it read?</legend>
            {collections.map((item) => (
              <label key={item.id} className="check">
                <input type="checkbox" checked={chosen.includes(item.id)} onChange={(event) => setChosen(event.target.checked ? [...chosen, item.id] : chosen.filter((id) => id !== item.id))} />
                <span>{item.name}<small>{item.about || plural(item.documents, "document")}</small></span>
              </label>
            ))}
          </fieldset>
          <label className="check">
            <input type="checkbox" checked={suggest} onChange={(event) => setSuggest(event.target.checked)} />
            It may suggest notes. You review each one first.
          </label>
          {make.error && <Problem error={make.error} />}
          <div className="actions"><button className="primary" disabled={make.isPending}>Make the card</button></div>
        </form>
      )}
    </Dialog>
  );
}

export function Cards() {
  const cards = useQuery({ queryKey: ["cards"], queryFn: api.cards, refetchInterval: 4000 });
  const library = useQuery({ queryKey: ["library"], queryFn: api.library });
  const [making, setMaking] = useState(false);
  const error = cards.error ?? library.error;
  if (error) return <Page title="Cards"><Problem error={error} retry={() => { cards.refetch(); library.refetch(); }} /></Page>;
  if (!cards.data || !library.data) return <Page title="Cards"><Loading what="your cards" /></Page>;
  const working = cards.data.cards.filter((card) => !card.revoked_at).length;
  const { collections } = library.data;
  return (
    <Page
      title={working === 0 ? "No assistant can read your library" : `${plural(working, "assistant")} can read your library`}
      lead="Each AI assistant gets its own card. It can search the collections you tick and can't tell that the rest exist."
      actions={<button type="button" className="primary" onClick={() => setMaking(true)}>New card</button>}
    >
      {cards.data.cards.length === 0 ? (
        <Empty title="Make the first card"><p>Name the assistant and choose what it may read. You then get settings to paste into it.</p></Empty>
      ) : (
        <ul className="papers">{cards.data.cards.map((card) => <PaperCard key={card.id} card={card} collections={collections} />)}</ul>
      )}
      {making && <NewCard collections={collections} folder={cards.data.data_dir} onClose={() => setMaking(false)} />}
    </Page>
  );
}
