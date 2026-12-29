import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";
import type { Collection, Doc } from "../api";
import { api } from "../api";
import { readFile } from "../http";
import { Dialog, Empty, Loading, Page, plural, Problem, when } from "../ui";

function Shelf({ collection, documents }: { collection: Collection; documents: Doc[] }) {
  const client = useQueryClient();
  const [note, setNote] = useState("");
  const refresh = () => client.invalidateQueries({ queryKey: ["library"] });
  const add = useMutation({
    mutationFn: async (files: File[]) => {
      const counts: Record<string, number> = {};
      for (const file of files) {
        const { result } = await api.addFile(collection.id, await readFile(file));
        counts[result] = (counts[result] ?? 0) + 1;
      }
      return Object.entries(counts).map(([result, count]) => `${count} ${result}`).join(", ");
    },
    onMutate: () => setNote("Reading"),
    onSuccess: (text) => setNote(`${text}.`),
    onError: () => setNote(""),
    onSettled: refresh,
  });
  const remove = useMutation({ mutationFn: () => api.removeCollection(collection.id), onSuccess: refresh });
  return (
    <section className="block" aria-labelledby={collection.id}>
      <div className="block-head">
        <div>
          <h2 id={collection.id}>{collection.name}</h2>
          {collection.about && <p className="muted">{collection.about}</p>}
        </div>
        <div className="actions">
          <span role="status">{note}</span>
          <label className="button file">
            Add files<span className="hidden"> to {collection.name}</span>
            <input
              type="file"
              multiple
              accept=".txt,.md,.pdf"
              onChange={(event) => {
                const files = [...(event.target.files ?? [])];
                event.target.value = "";
                if (files.length) add.mutate(files);
              }}
            />
          </label>
        </div>
      </div>
      {(add.error ?? remove.error) && <Problem error={(add.error ?? remove.error) as Error} />}
      {documents.length === 0 ? (
        <Empty title="Nothing here yet">
          <p>Add text, Markdown or PDF files up to 10 MB each.</p>
          <button type="button" className="quiet" onClick={() => remove.mutate()}>Delete this collection</button>
        </Empty>
      ) : (
        <div className="scroll" role="region" aria-label={`${collection.name} documents`} tabIndex={0}>
          <table className="docs">
            <thead><tr><th scope="col">Document</th><th scope="col">Version</th><th scope="col">Added</th><th scope="col" className="num">Passages</th></tr></thead>
            <tbody>
              {documents.map((item) => (
                <tr key={item.id}>
                  <th scope="row"><Link to={`/library/${item.id}`}>{item.name}</Link></th>
                  <td>{item.version}</td><td>{when(item.added_at)}</td><td className="num">{item.passages}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function ByMeaning() {
  const client = useQueryClient();
  const state = useQuery({ queryKey: ["meaning"], queryFn: api.meaning, refetchInterval: (query) => (query.state.data?.choice && query.state.data.ready < query.state.data.total ? 1000 : false) });
  const set = useMutation({ mutationFn: api.setMeaning, onSettled: () => client.invalidateQueries({ queryKey: ["meaning"] }) });
  const data = state.data;
  const models = data?.servers.flatMap((server) => server.embedding.map((model) => ({ place: server.id, name: server.name, model }))) ?? [];
  return (
    <section className="block">
      <h2>Search by meaning</h2>
      <p className="muted">Word search needs nothing extra. An embedding model on this computer can also find passages that use different words.</p>
      <div className="panel meaning">
        {state.isLoading && <Loading what="models" />}
        {(state.error ?? set.error) && <Problem error={(state.error ?? set.error) as Error} />}
        {data?.choice && (
          <>
            <p><strong>On</strong>, using {data.choice.model}. {data.ready} of {plural(data.total, "passage")} ready.</p>
            {data.problem && <p className="notice" role="status">{data.problem}</p>}
            <button type="button" onClick={() => set.mutate({ place: null, model: "" })}>Turn off</button>
          </>
        )}
        {data && !data.choice && models.length === 0 && <p>Off. To use it, start LM Studio or Ollama with an embedding model.</p>}
        {data && !data.choice && models.map((item) => (
          <p key={`${item.place}${item.model}`} className="actions">
            <button type="button" disabled={set.isPending} onClick={() => set.mutate({ place: item.place, model: item.model })}>Turn on</button>
            <span>{item.model} in {item.name}</span>
          </p>
        ))}
      </div>
    </section>
  );
}

function NewCollection({ onClose }: { onClose: () => void }) {
  const client = useQueryClient();
  const [name, setName] = useState("");
  const [about, setAbout] = useState("");
  const make = useMutation({
    mutationFn: () => api.addCollection({ name, about }),
    onSuccess: async () => { await client.invalidateQueries({ queryKey: ["library"] }); onClose(); },
  });
  return (
    <Dialog title="New collection" onClose={onClose}>
      <form className="form" onSubmit={(event) => { event.preventDefault(); make.mutate(); }}>
        <label>Name<input value={name} onChange={(event) => setName(event.target.value)} maxLength={80} required /></label>
        <label>What is in it? (optional)<input value={about} onChange={(event) => setAbout(event.target.value)} maxLength={200} /></label>
        <p className="muted small">Assistants with access see the name and description.</p>
        {make.error && <Problem error={make.error} />}
        <div className="actions"><button className="primary" disabled={make.isPending}>Make the collection</button></div>
      </form>
    </Dialog>
  );
}

export function Library() {
  const library = useQuery({ queryKey: ["library"], queryFn: api.library });
  const [making, setMaking] = useState(false);
  if (library.error) return <Page title="Library"><Problem error={library.error} retry={() => library.refetch()} /></Page>;
  if (!library.data) return <Page title="Library"><Loading what="your library" /></Page>;
  const { collections, documents } = library.data;
  return (
    <Page
      title={`${plural(documents.length, "document")} in ${plural(collections.length, "collection")}`}
      lead="A new card starts with no access. Adding a file with the same name makes a new version."
      actions={<><a className="button" href="/api/export.jsonl" download>Export all</a><button type="button" className="primary" onClick={() => setMaking(true)}>New collection</button></>}
    >
      {collections.length === 0 && <Empty title="Start with a collection"><p>A collection is a group of documents you share together, such as Work or Recipes.</p></Empty>}
      {collections.map((item) => <Shelf key={item.id} collection={item} documents={documents.filter((row) => row.collection_id === item.id)} />)}
      <ByMeaning />
      {making && <NewCollection onClose={() => setMaking(false)} />}
    </Page>
  );
}
