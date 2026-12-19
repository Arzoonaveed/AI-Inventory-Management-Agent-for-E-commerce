import React from 'react';
import { api } from '../api.js';
import Icon from '../components/Icon.jsx';
import { ViewHead, Panel, StatCard, FooterNote, DataTable, Loading } from '../components/Primitives.jsx';

const SAMPLE = {
  products: 'sku,name,category,price,cost,min_stock_threshold,supplier,current_stock\nSKU-9001,Example Product,Electronics,49.99,30.00,20,Example Supplier,100\n',
  sales: 'sku,quantity,unit_price,sale_date,channel\nSKU-0001,3,58.63,2026-11-01,web\n',
};

const MAX_PREVIEW_ROWS = 50;

export default function Import({ mode, onImported }) {
  const [kind, setKind] = React.useState('products');
  const [csvText, setCsvText] = React.useState('');
  const [fileName, setFileName] = React.useState('');
  const [dragging, setDragging] = React.useState(false);
  const [onDuplicate, setOnDuplicate] = React.useState('skip');
  const [state, setState] = React.useState({ busy: '', preview: null, result: null, error: null });

  const readFile = async (file) => {
    if (!file) return;
    const text = await file.text();
    setCsvText(text);
    setFileName(file.name);
    setState({ busy: '', preview: null, result: null, error: null });
  };

  const onDrop = (event) => {
    event.preventDefault();
    setDragging(false);
    readFile(event.dataTransfer.files?.[0]);
  };

  const switchKind = (next) => {
    setKind(next);
    setCsvText('');
    setFileName('');
    setState({ busy: '', preview: null, result: null, error: null });
  };

  const downloadTemplate = async () => {
    try {
      const template = await api.importTemplate(kind);
      const url = URL.createObjectURL(new Blob([template.csv], { type: 'text/csv;charset=utf-8' }));
      const link = document.createElement('a');
      link.href = url;
      link.download = template.filename;
      link.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setState((s) => ({ ...s, error: err.message }));
    }
  };

  const useSample = () => {
    setCsvText(SAMPLE[kind]);
    setFileName(`sample_${kind}.csv`);
    setState({ busy: '', preview: null, result: null, error: null });
  };

  const runPreview = async () => {
    setState({ busy: 'preview', preview: null, result: null, error: null });
    try {
      const preview = await api.importPreview({ kind, csv_text: csvText, on_duplicate: onDuplicate });
      setState({ busy: '', preview, result: null, error: null });
    } catch (err) {
      setState({ busy: '', preview: null, result: null, error: err.message });
    }
  };

  const runCommit = async () => {
    setState((s) => ({ ...s, busy: 'commit', error: null, result: null }));
    try {
      const result = await api.importCommit({ kind, csv_text: csvText, on_duplicate: onDuplicate });
      setState({ busy: '', preview: null, result, error: null });
      onImported?.();
    } catch (err) {
      setState((s) => ({ ...s, busy: '', error: err.message }));
    }
  };

  const { busy, preview, result, error } = state;
  const canAct = csvText.trim().length > 0 && !busy;
  const previewRows = (preview?.rows || []).slice(0, MAX_PREVIEW_ROWS);
  const previewColumns = previewRows.length
    ? Object.keys(previewRows[0]).filter((k) => k !== '_row').map((key) => ({ key, label: key.replaceAll('_', ' ') }))
    : [];

  return (
    <div className="view">
      <ViewHead
        title="Import products & sales"
        subtitle="Bulk-load catalogue data from a CSV file. Every row is validated first and the database is backed up before writing."
        actions={
          <span className={`badge ${mode}`}>
            <span className="dot" /> {mode === 'live' ? 'Live database' : 'Backend offline'}
          </span>
        }
      />

      <div aria-live="polite" className="sr-only">
        {result ? `Import finished: ${result.inserted} inserted, ${result.skipped} skipped.` : ''}
        {error ? `Import failed: ${error}` : ''}
      </div>

      <div className="import-grid">
        <div>
          <Panel title="1 · Choose what to import">
            <div className="seg" role="group" aria-label="Import type">
              <button type="button" aria-pressed={kind === 'products'} onClick={() => switchKind('products')}>
                Products + stock
              </button>
              <button type="button" aria-pressed={kind === 'sales'} onClick={() => switchKind('sales')}>
                Sales history
              </button>
            </div>
            <p className="subtle" style={{ marginTop: 10 }}>
              {kind === 'products'
                ? 'Creates new products and their inventory level, or updates existing SKUs.'
                : 'Appends sales transactions. The SKU must already exist in the catalogue.'}
            </p>
            <div className="template-row" style={{ marginTop: 12, marginBottom: 0 }}>
              <button type="button" className="btn sm" onClick={downloadTemplate}>
                <Icon name="download" /> Download CSV template
              </button>
              <button type="button" className="btn sm ghost" onClick={useSample}>
                Paste sample data
              </button>
            </div>
          </Panel>

          <Panel title="2 · Add your CSV">
            <label
              className={`dropzone ${dragging ? 'dragging' : ''}`}
              htmlFor="csv-file"
              onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
              onDragLeave={() => setDragging(false)}
              onDrop={onDrop}
            >
              <Icon name="upload" />
              <strong>Drop a CSV here, or click to browse</strong>
              <span className="sub">Comma-separated values with a header row · up to 2 MB</span>
              <input
                id="csv-file"
                className="sr-only"
                type="file"
                accept=".csv,text/csv"
                onChange={(e) => readFile(e.target.files?.[0])}
              />
            </label>

            {fileName && (
              <p className="subtle" style={{ marginTop: 8 }}>
                Loaded: <span className="code">{fileName}</span>
              </p>
            )}

            <label htmlFor="csv-text" className="field-label" style={{ display: 'block', margin: '16px 0 6px' }}>
              …or paste the CSV directly
            </label>
            <textarea
              id="csv-text"
              className="csv-editor"
              value={csvText}
              onChange={(e) => {
                setCsvText(e.target.value);
                setFileName('');
                setState({ busy: '', preview: null, result: null, error: null });
              }}
              placeholder={SAMPLE[kind]}
              spellCheck={false}
              aria-describedby="csv-help"
            />
            <p id="csv-help" className="subtle" style={{ marginTop: 6 }}>
              Header names are flexible (e.g. <span className="code">stock</span> or{' '}
              <span className="code">current_stock</span>). Dates must be <span className="code">YYYY-MM-DD</span>.
            </p>

            {kind === 'products' && (
              <div style={{ marginTop: 12 }}>
                <span className="field-label" style={{ display: 'block', marginBottom: 6 }}>
                  When a SKU already exists
                </span>
                <div className="seg" role="group" aria-label="Duplicate handling">
                  <button type="button" aria-pressed={onDuplicate === 'skip'} onClick={() => setOnDuplicate('skip')}>
                    Skip it
                  </button>
                  <button type="button" aria-pressed={onDuplicate === 'update'} onClick={() => setOnDuplicate('update')}>
                    Update it
                  </button>
                </div>
              </div>
            )}

            <div className="import-actions">
              <button type="button" className="btn" onClick={runPreview} disabled={!canAct}>
                {busy === 'preview' ? 'Validating…' : 'Validate & preview'}
              </button>
              <button type="button" className="btn primary" onClick={runCommit} disabled={!canAct}>
                {busy === 'commit' ? 'Importing…' : 'Import now'}
              </button>
            </div>
            {(busy === 'preview' || busy === 'commit') && <Loading label={busy === 'preview' ? 'Validating rows…' : 'Writing to the database…'} />}
          </Panel>
        </div>

        <div>
          <Panel title="What happens on import" note="Safety">
            <ul className="subtle" style={{ paddingLeft: 18, margin: 0, lineHeight: 1.8 }}>
              <li>Every row is parsed and validated.</li>
              <li>Invalid rows are reported with their CSV row number.</li>
              <li>The database is copied to <span className="code">data/backups/</span> first.</li>
              <li>Writes run in one transaction — all or nothing.</li>
              <li>The agent is never involved: this is deterministic code.</li>
            </ul>
          </Panel>

          {error && (
            <div className="banner" role="alert">
              <Icon name="alert" />
              <div><strong>Could not complete. </strong>{error}</div>
            </div>
          )}

          {result && (
            <Panel title="Import complete">
              <div className="import-success" role="status">
                <strong>{result.inserted}</strong> {kind === 'products' ? 'product(s) inserted' : 'sale(s) inserted'}
                {result.updated > 0 && <> · <strong>{result.updated}</strong> updated</>}
                {result.skipped > 0 && <> · {result.skipped} skipped</>}
                .
              </div>
              {result.unknown_skus?.length > 0 && (
                <p className="subtle" style={{ marginTop: 8 }}>
                  Unknown SKUs skipped: <span className="code">{result.unknown_skus.slice(0, 12).join(', ')}</span>
                  {result.unknown_skus.length > 12 ? '…' : ''}
                </p>
              )}
              {result.backup && (
                <p className="subtle" style={{ marginTop: 8 }}>
                  Backup saved: <span className="code">{result.backup}</span>
                </p>
              )}
            </Panel>
          )}
        </div>
      </div>

      {preview && (
        <>
          <div className="grid stats" style={{ marginTop: 8 }}>
            <StatCard label="Valid rows" value={preview.summary.valid} hint="Ready to import" />
            <StatCard label="New records" value={preview.summary.new} hint={kind === 'products' ? 'New SKUs' : 'Matched SKUs'} />
            <StatCard
              label={kind === 'products' ? 'Already exist' : 'Unknown SKU'}
              value={preview.summary.existing}
              hint={kind === 'products' ? `Will ${onDuplicate === 'update' ? 'update' : 'skip'}` : 'Will be skipped'}
            />
            <StatCard
              label="Row errors"
              value={preview.summary.errors}
              hint="Must be fixed first"
              tone={preview.summary.errors ? 'var(--danger)' : undefined}
            />
          </div>

          <Panel title="Validation errors" note={`${preview.errors.length} found`}>
            {preview.errors.length === 0 ? (
              <p className="subtle" style={{ margin: 0 }}>No errors. Every row passed validation.</p>
            ) : (
              <div className="error-list">
                {preview.errors.map((err, i) => (
                  <div className="error-item" key={i}>
                    <span className="row-no">{err.row ? `row ${err.row}` : 'file'}</span>
                    <span><strong>{err.field}:</strong> {err.message}</span>
                  </div>
                ))}
              </div>
            )}
          </Panel>

          <Panel title="Data preview" note={`First ${previewRows.length} of ${preview.rows.length} valid row(s)`} flush>
            <DataTable
              columns={previewColumns}
              rows={previewRows}
              rowKey={(r) => `${r._row}-${r.sku}`}
            />
          </Panel>
        </>
      )}

      <FooterNote>
        Imports are idempotent-safe: re-importing the same file with “Skip” leaves existing products untouched.
        Restore a backup from <span className="code">data/backups/</span> if an import needs to be rolled back.
      </FooterNote>
    </div>
  );
}
