import { useState } from "react";

export default function MabSelectEvidence() {
  const [pending, setPending] = useState(false);
  const [notice, setNotice] = useState("");

  async function openPdf(token) {
    // Reserve the tab during the click. No external URL is loaded before the registry check.
    const tab = window.open("about:blank", "_blank");
    if (!tab) {
      setNotice("Allow pop-ups to open the original PDF.");
      return;
    }
    tab.opener = null;
    setPending(true);
    setNotice("");
    try {
      const { response } = await callAction({ name: "mabselect_open_pdf", payload: { token } });
      if (response?.status === "available") {
        tab.location.replace(response.url);
        return;
      }
      tab.close();
      setNotice(response?.status === "held" ? "This source is held. No PDF opened." : "PDF unavailable. Reopen the citation and try again.");
    } catch {
      tab.close();
      setNotice("PDF unavailable. Reopen the citation and try again.");
    } finally {
      setPending(false);
    }
  }

  const clarification = props.groups.some((group) => group.clarification);
  return (
    <section className="space-y-4 break-words" aria-label="Reviewed evidence">
      <h2 className="text-xl font-semibold">Reviewed evidence</h2>
      {props.held
        ? <p role="status">Source held. Only independently supported evidence is shown.</p>
        : <p>Selected citation: <strong>{props.selected}</strong></p>}
      {clarification && <p><strong>Clarification context.</strong> Use these excerpts to clarify the request.</p>}
      <p className="text-sm text-muted-foreground">The panel reflects the last authority check. The original PDF may include material outside the reviewed excerpts.</p>
      <p role="status">{notice}</p>
      {props.cards.map((card) => (
        <article className="space-y-2 rounded-md border p-3" key={card.source_id}>
          <h3 className="font-semibold">{card.source_id} · PDF page {card.pdf_page_1based}</h3>
          <p className="text-sm">Cytiva handbook · {card.document_reference} · Printed page {card.printed_page_label}</p>
          <p>{card.scope}</p>
          <p className="font-semibold">Extrait revu du manuel</p>
          <blockquote className="whitespace-pre-wrap border-l-2 pl-3">{card.quote}</blockquote>
          {card.pdf_token
            ? <button type="button" className="min-h-11 rounded-md border px-3 text-sm font-medium hover:bg-muted focus-visible:outline focus-visible:outline-2" disabled={pending}
                aria-label={"Open original PDF (external) for " + card.source_id + ", page " + card.pdf_page_1based}
                onClick={() => openPdf(card.pdf_token)}>
                Open original PDF (external), page {card.pdf_page_1based}
              </button>
            : <p>Original PDF link unavailable for this source.</p>}
        </article>
      ))}
      <h3 className="font-semibold">Scope and conditions</h3>
      {props.groups.map((group) => (
        <section className="rounded-md border p-3" key={group.review_scope}>
          <ul className="list-disc space-y-1 pl-5">
            {group.labels.map((label) => <li key={label}>{label}</li>)}
          </ul>
          <p className="mt-2 text-sm"><strong>Sources for this group:</strong> {group.source_ids.join(", ")}</p>
        </section>
      ))}
    </section>
  );
}
