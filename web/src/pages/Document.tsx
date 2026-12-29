import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";
import type { DocText } from "../api";
import { api } from "../api";
import { Loading, Page, Problem, when } from "../ui";

/** The text as saved, with page marks and the cited words highlighted at their exact position. */
function Body({ data, start, stop }: { data: DocText; start: number; stop: number }) {
  const target = useRef<HTMLElement>(null);
  useEffect(() => target.current?.scrollIntoView({ block: "center" }), [data, start]);
  // Python counts whole characters and JavaScript counts UTF-16 units, so cut by character.
  const letters = Array.from(data.text);
  const edges = [0, ...data.breaks, letters.length];
  const cut = (from: number, to: number) => letters.slice(from, to).join("");
  return (
    <div className="page-text">
      {edges.slice(0, -1).map((low, index) => {
        const high = edges[index + 1] ?? letters.length;
        const from = Math.min(Math.max(start, low), high);
        const to = Math.max(Math.min(stop, high), from);
        return (
          <section key={low} aria-label={data.breaks.length ? `Page ${index + 1}` : data.name}>
            {data.breaks.length > 0 && <p className="muted small">Page {index + 1}</p>}
            {cut(low, from)}{to > from && <mark ref={target}>{cut(from, to)}</mark>}{cut(to, high)}
          </section>
        );
      })}
    </div>
  );
}

export function DocumentPage() {
  const { id = "" } = useParams();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const client = useQueryClient();
  const [confirming, setConfirming] = useState(false);
  const query = useQuery({ queryKey: ["document", id, params.get("version")], queryFn: () => api.document(id, params.get("version")), gcTime: 0 });
  const remove = useMutation({
    mutationFn: () => api.removeDocument(id),
    onSuccess: () => { client.removeQueries({ queryKey: ["library"] }); navigate("/library"); },
  });
  if (query.error) return <Page title="Document not available"><Problem error={query.error} /><Link to="/library">Go to the library</Link></Page>;
  if (!query.data) return <Page title="Document"><Loading what="the document" /></Page>;
  const data = query.data;
  return (
    <Page
      title={data.name}
      lead={`${data.collection}, version ${data.version}, added ${when(data.added_at)}`}
      actions={confirming ? (
        <>
          <button type="button" className="danger" autoFocus disabled={remove.isPending} onClick={() => remove.mutate()}>Delete every version for good</button>
          <button type="button" className="quiet" onClick={() => setConfirming(false)}>Keep it</button>
        </>
      ) : <button type="button" className="quiet" onClick={() => setConfirming(true)}>Delete</button>}
    >
      {!data.current && <p className="notice">This is an older version, kept so past citations still open. It no longer appears in search. <Link to={`/library/${id}`}>Open version {data.latest}</Link></p>}
      {remove.error && <Problem error={remove.error} />}
      <Body data={data} start={Number(params.get("start") ?? 0)} stop={Number(params.get("stop") ?? 0)} />
    </Page>
  );
}
