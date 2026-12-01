import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

function EvidenceNode({ node, kind, label }) {
  return (
    <details className="graph-evidence-node" data-kind={kind}>
      <summary>
        <span className="graph-evidence-label">{label}</span>
        <strong>{node.name}</strong>
      </summary>
      <ul className="graph-evidence-citations" aria-label="Citations">
        {node.citations.map((citation, index) => (
          <li key={index}>
            <p>{citation.text}</p>
            {citation.links?.map((link) => (
              <div key={`${link.url}-${link.pages}`}>
                <a href={link.url} target="_blank" rel="noopener noreferrer">
                  PDF {citation.document}{link.pages && ` · ${link.pages.includes("–") ? "pages" : "page"} ${link.pages}`}
                </a>
              </div>
            ))}
          </li>
        ))}
      </ul>
    </details>
  );
}

function RetainedPath({ path }) {
  return (
    <section className="graph-evidence-path" aria-label={path.symptom.name}>
      <EvidenceNode node={path.symptom} kind="symptom" label="Symptôme" />
      <ul className="graph-evidence-branches">
        {path.causes.map((cause, index) => (
          <li className="graph-evidence-branch graph-evidence-edge" key={index}>
            <EvidenceNode node={cause} kind="cause" label="Cause possible" />
            <ul className="graph-evidence-actions">
              {cause.actions.map((action, index) => (
                <li className="graph-evidence-edge" key={index}>
                  <EvidenceNode node={action} kind="action" label="Action documentée" />
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ul>
    </section>
  );
}

export default function GraphEvidence() {
  const { paths, searches, status } = props;
  return (
    <div className="graph-evidence">
      <Tabs defaultValue="paths">
        <TabsList aria-label="Preuves de la réponse">
          <TabsTrigger value="paths">Graphe de la réponse</TabsTrigger>
          <TabsTrigger value="cypher">Cypher exécuté</TabsTrigger>
        </TabsList>
        <TabsContent value="paths">
          {paths.length ? (
            <>
              <p className="graph-evidence-hint">Ouvrez un nœud pour consulter ses citations.</p>
              {paths.map((path, index) => <RetainedPath path={path} key={index} />)}
            </>
          ) : (
            <p className="graph-evidence-empty">
              {status === "refuse" ? "Aucun chemin retenu pour cette réponse." : "Aucun chemin disponible."}
            </p>
          )}
        </TabsContent>
        <TabsContent value="cypher">
          {searches.length ? searches.map((search, index) => (
            <section className="graph-evidence-query" key={index}>
              <h3>Recherche {index + 1}</h3>
              <p>
                Score {search.score === null ? "indisponible" : search.score.toFixed(2)}
                {" · Seuil "}{search.threshold.toFixed(2)}
              </p>
              <pre aria-label="Requête Cypher"><code>{search.cypher}</code></pre>
              <h4>Paramètres liés</h4>
              <pre><code>{JSON.stringify(search.parameters, null, 2)}</code></pre>
            </section>
          )) : <p className="graph-evidence-empty">Aucune recherche Neo4j exécutée.</p>}
        </TabsContent>
      </Tabs>
    </div>
  );
}
