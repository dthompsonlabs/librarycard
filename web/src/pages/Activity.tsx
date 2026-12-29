import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import type { Entry } from "../api";
import { api } from "../api";
import type { Tone } from "../ui";
import { Empty, Loading, Page, Problem, Status, when } from "../ui";

const OUTCOME: Record<Entry["outcome"], [string, Tone]> = { read: ["Read", "good"], nothing: ["Nothing found", "muted"], refused: ["Refused", "bad"], saved: ["Waiting for you", "info"] };

export function Activity() {
  const query = useQuery({ queryKey: ["activity"], queryFn: api.activity, refetchInterval: 4000 });
  if (query.error) return <Page title="Activity"><Problem error={query.error} retry={() => query.refetch()} /></Page>;
  if (!query.data) return <Page title="Activity"><Loading what="the record" /></Page>;
  const refused = query.data.filter((row) => row.outcome === "refused").length;
  return (
    <Page title={refused ? `${refused} refused, out of ${query.data.length} requests` : "Nothing was refused"} lead="The latest 300 requests from assistants. Your own searches aren't recorded.">
      {query.data.length === 0 ? <Empty title="Nothing yet"><p>Requests appear here when an assistant uses its card.</p></Empty> : (
        <div className="scroll" role="region" aria-label="Requests" tabIndex={0}>
          <table>
            <thead><tr><th scope="col">When</th><th scope="col">Card</th><th scope="col">Request</th><th scope="col">Result</th><th scope="col">Documents</th></tr></thead>
            <tbody>
              {query.data.map((row) => (
                <tr key={row.id}>
                  <td className="nowrap">{when(row.at)}{row.example === 1 && <small>Example</small>}</td>
                  <th scope="row">{row.card_name}</th>
                  <td>{row.action}<small>{row.detail}</small></td>
                  <td><Status tone={OUTCOME[row.outcome][1]}>{OUTCOME[row.outcome][0]}</Status></td>
                  <td>{row.sources.map((item, index) => <span key={index} className="source">{item.document_id ? <Link to={`/library/${item.document_id}`}>{item.name}</Link> : item.name}</span>)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Page>
  );
}
