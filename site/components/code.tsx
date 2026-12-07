export function Code({ label, blocks }: { label?: string; blocks: string[] }) {
  return (
    <div className="code">
      {label ? <span className="code__label">{label}</span> : null}
      {blocks.map((block, index) => (
        <pre key={index}>
          <code>{block}</code>
        </pre>
      ))}
    </div>
  );
}
