export default function MarkdownTableRenderer({ content }: { content: string }) {
  if (!content || !content.includes("|") || !content.includes("---")) {
    return <pre className="mt-2 p-3 bg-muted/30 rounded text-xs overflow-x-auto whitespace-pre-wrap break-all">{content}</pre>;
  }
  const lines = content.trim().split("\n").filter(l => l.trim());
  if (lines.length < 2) return <pre className="mt-2 p-3 bg-muted/30 rounded text-xs overflow-x-auto whitespace-pre-wrap">{content}</pre>;
  const parseCell = (cell: string) => cell.replace(/^\||\|$/g, "").trim();
  const headerLine = lines[0];
  const headers = headerLine.split("|").map(parseCell).filter(h => h);
  const dataLines = lines.slice(2);
  const rows = dataLines.map(line => line.split("|").map(parseCell));
  return (
    <div className="mt-3 overflow-x-auto rounded-lg border border-border">
      <table className="min-w-full text-xs">
        <thead>
          <tr className="bg-muted/50">
            {headers.map((h, i) => (
              <th key={i} className="px-3 py-2 text-left font-medium text-foreground whitespace-nowrap border-b border-border">{h}</th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-border">
          {rows.map((row, ri) => (
            <tr key={ri} className="hover:bg-muted/20 transition-colors">
              {row.map((cell, ci) => (
                <td key={ci} className="px-3 py-2 text-muted-foreground whitespace-nowrap max-w-[200px] truncate" title={cell}>{cell}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
