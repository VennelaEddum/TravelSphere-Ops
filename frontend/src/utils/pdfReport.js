const escapeHtml = (value) =>
  String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');

export const printPdfReport = ({
  title = 'TravelSphere Report',
  subtitle = '',
  kpis = [],
  columns = [],
  rows = [],
  landscape = false,
  emptyMessage = 'No records available for the selected filters.'
}) => {
  const generatedAt = new Date().toISOString().replace('T', ' ').slice(0, 16) + ' UTC';
  const colgroupHtml = columns
    .map((col) => `<col style="width: ${col.width || 'auto'};" />`)
    .join('');

  const headerHtml = columns
    .map((col) => `<th>${escapeHtml(col.label)}</th>`)
    .join('');

  const bodyHtml = rows.length
    ? rows
        .map(
          (row) =>
            `<tr>${columns
              .map((col) => {
                const raw = typeof col.render === 'function' ? col.render(row) : row[col.key];
                const cellText = raw === null || raw === undefined || raw === '' ? '—' : raw;
                const cellHtml = col.bold
                  ? `<strong>${escapeHtml(cellText)}</strong>`
                  : escapeHtml(cellText);
                return `<td>${cellHtml}</td>`;
              })
              .join('')}</tr>`
        )
        .join('')
    : `<tr><td colspan="${Math.max(columns.length, 1)}" style="text-align:center;color:#64748b;padding:14px;">${escapeHtml(emptyMessage)}</td></tr>`;

  const kpiHtml = kpis.length
    ? `<div class="kpis" style="grid-template-columns: repeat(${Math.min(kpis.length, 4)}, 1fr);">
        ${kpis
          .map(
            (k) =>
              `<div class="kpi"><span>${escapeHtml(k.label)}</span><strong>${escapeHtml(k.value)}</strong></div>`
          )
          .join('')}
      </div>`
    : '';

  const html = `<!doctype html>
<html>
<head>
  <meta charset="utf-8" />
  <title>${escapeHtml(title)}</title>
  <style>
    @page { size: ${landscape ? 'landscape' : 'portrait'}; margin: 14mm; }
    body { font-family: Arial, Helvetica, sans-serif; color: #0f172a; margin: 0; }
    .header { border-bottom: 3px solid #0f766e; padding-bottom: 10px; margin-bottom: 14px; }
    h1 { margin: 0 0 4px; font-size: 20px; color: #0f172a; }
    .muted { color: #64748b; font-size: 11px; }
    .kpis { display: grid; gap: 8px; margin-bottom: 14px; }
    .kpi { border: 1px solid #cbd5e1; border-radius: 6px; padding: 8px 10px; background: #f8fafc; }
    .kpi span { display: block; color: #64748b; font-size: 10px; text-transform: uppercase; letter-spacing: 0.03em; }
    .kpi strong { display: block; margin-top: 4px; font-size: 15px; color: #0f172a; }
    table { width: 100%; border-collapse: collapse; table-layout: fixed; font-size: 10.5px; }
    th, td { border: 1px solid #cbd5e1; padding: 5px 6px; text-align: left; vertical-align: top; overflow-wrap: anywhere; line-height: 1.35; }
    th { background: #f1f5f9; font-weight: 700; color: #334155; }
    tr { page-break-inside: avoid; break-inside: avoid; }
    thead { display: table-header-group; }
    @media print { body { -webkit-print-color-adjust: exact; print-color-adjust: exact; } }
  </style>
</head>
<body>
  <div class="header">
    <h1>${escapeHtml(title)}</h1>
    <div class="muted">Generated ${escapeHtml(generatedAt)}${subtitle ? ` · ${escapeHtml(subtitle)}` : ''}</div>
  </div>
  ${kpiHtml}
  <table>
    <colgroup>${colgroupHtml}</colgroup>
    <thead><tr>${headerHtml}</tr></thead>
    <tbody>${bodyHtml}</tbody>
  </table>
</body>
</html>`;

  const iframe = document.createElement('iframe');
  iframe.style.position = 'fixed';
  iframe.style.right = '0';
  iframe.style.bottom = '0';
  iframe.style.width = '0';
  iframe.style.height = '0';
  iframe.style.border = '0';
  iframe.setAttribute('aria-hidden', 'true');
  document.body.appendChild(iframe);

  const cleanup = () => {
    setTimeout(() => {
      if (iframe.parentNode) iframe.parentNode.removeChild(iframe);
    }, 500);
  };

  const win = iframe.contentWindow;
  const doc = win?.document;
  if (!win || !doc) {
    cleanup();
    return;
  }

  doc.open();
  doc.write(html);
  doc.close();
  win.onafterprint = cleanup;
  setTimeout(() => {
    win.focus();
    win.print();
  }, 150);
};
