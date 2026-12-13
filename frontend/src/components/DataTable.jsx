// A table inside a card, with the header and cell styles every page uses.

const headCell = { padding: "12px 16px", fontSize: 11.5, color: "var(--ink-soft)", textTransform: "uppercase" };
const cell = { padding: "10px 16px" };

export function Th({ children, style }) {
  return <th style={{ ...headCell, ...style }}>{children}</th>;
}

export function Td({ children, style }) {
  return <td style={{ ...cell, ...style }}>{children}</td>;
}

export function Row({ children }) {
  return (
    <tr className="data-row" style={{ borderTop: "1px solid var(--border)" }}>
      {children}
    </tr>
  );
}

/** Shown in place of rows when there is nothing yet. */
export function EmptyRow({ colSpan, children }) {
  return (
    <tr>
      <td colSpan={colSpan} style={{ padding: 16, color: "var(--ink-faint)" }}>
        {children}
      </td>
    </tr>
  );
}

/** `actions` (buttons) sit to the right of the title. */
export default function DataTable({ title, description, actions, head, children, style }) {
  return (
    <div className="card" style={{ padding: 0, overflow: "hidden", marginBottom: 20, ...style }}>
      {title && (
        <div style={{ padding: "18px 22px 4px", display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
          <div style={{ flex: 1, minWidth: 260 }}>
            <h3 style={{ fontSize: 16 }}>{title}</h3>
            {description && <p style={{ fontSize: 12.5, color: "var(--ink-faint)", marginTop: 4 }}>{description}</p>}
          </div>
          {actions}
        </div>
      )}
      <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13, marginTop: title ? 10 : 0 }}>
        <thead>
          <tr style={{ background: "var(--surface-soft)", textAlign: "left" }}>{head}</tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}
