import React from 'react';
import { api } from '../api';
import Icon from '../components/Icon.jsx';
import { DataTable, FooterNote } from '../components/Primitives.jsx';
import {
  PageHeader,
  MetricGrid,
  MetricCard,
  Section,
  Segmented,
  Alert,
  AlertAction,
} from '../components/UI.jsx';

const SAMPLE = {
  products: 'sku,name,category,price,cost,min_stock_threshold,supplier,current_stock\nSKU-9001,Example Product,Electronics,49.99,30.00,20,Example Supplier,100\n',
  sales: 'sku,quantity,unit_price,sale_date,channel\nSKU-0001,3,58.63,2026-11-01,web\n',
};

const MAX_PREVIEW_ROWS = 50;

export default function Import({ mode, onImported, onNavigate }) {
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
  const rowCount = csvText.trim() ? csvText.trim().split(/\r?\n/).length - 1 : 0;
  const step = result ? 4 : preview ? 3 : csvText.trim() ? 2 : 1;

  return (
    <div className="view premium import-view">
      <PageHeader
        eyebrow="Operations"
        title="Import products & sales"
        subtitle="Bulk-load catalogue data from CSV. Every row is validated first, and the database is backed up before anything is written."
        actions={
          mode !== 'live' && mode !== 'loading' ? (
            <span className={`badge ${mode}`}>
              <span className="dot" /> Backend offline
            </span>
          ) : null
        }
      />

      <div className="import-steps" aria-label="Import progress">
        {['Choose data type', 'Add CSV', 'Validate', 'Import'].map((label, index) => (
          <div className={`import-step ${step >= index + 1 ? 'done' : ''} ${step === index + 1 ? 'current' : ''}`} key={label}>
            <span className="import-step-no">{step > index + 1 ? <Icon name="check" size={12} /> : index + 1}</span>
            <span>{label}</span>
          </div>
        ))}
      </div>

      <div aria-live="polite" className="sr-only">
        {result ? `Import finished: ${result.inserted} inserted, ${result.skipped} skipped.` : ''}
        {error ? `Import failed: ${error}` : ''}
      </div>

      <div className="import-layout">
        <div>
          <Section title="1 · Choose what to import" note="Products create or update SKUs; sales append transactions" icon="upload">
            <div className="import-type-grid">
              <button
                type="button"
                className={`import-type-card ${kind === 'products' ? 'selected' : ''}`}
                aria-pressed={kind === 'products'}
                onClick={() => switchKind('products')}
              >
                <span className="import-type-icon"><Icon name="products" size={19} /></span>
                <span className="import-type-copy">
                  <strong>Products + stock</strong>
                  <span>Creates new products with inventory, or updates existing SKUs.</span>
                </span>
                {kind === 'products' && <Icon name="check" size={15} className="import-type-check" />}
              </button>
              <button
                type="button"
                className={`import-type-card ${kind === 'sales' ? 'selected' : ''}`}
                aria-pressed={kind === 'sales'}
                onClick={() => switchKind('sales')}
              >
                <span className="import-type-icon"><Icon name="sales" size={19} /></span>
                <span className="import-type-copy">
                  <strong>Sales history</strong>
                  <span>Appends transactions. The SKU must already exist in the catalogue.</span>
                </span>
                {kind === 'sales' && <Icon name="check" size={15} className="import-type-check" />}
              </button>
            </div>

            <div className="template-row" style={{ marginTop: 14, marginBottom: 0 }}>
              <button type="button" className="btn sm" onClick={downloadTemplate}>
                <Icon name="download" /> Download CSV template
              </button>
              <button type="button" className="btn sm ghost" onClick={useSample}>
                Paste sample data
              </button>
              <span className="muted" style={{ marginLeft: 'auto' }}>
                <span className="mono">{rowCount}</span> data row{rowCount === 1 ? '' : 's'} loaded
              </span>
            </div>
          </Section>

          <Section title="2 · Add your CSV" note="Drop a file or paste the rows" icon="file">
            <label
              className={`dropzone ${dragging ? 'dragging' : ''}`}
              htmlFor="csv-file"
              onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
              onDragLeave={() => setDragging(false)}
              onDrop={onDrop}
            >
              <span className="dropzone-icon"><Icon name="upload" size={22} /></span>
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
              <p className="file-loaded">
                <Icon name="check" size={13} /> Loaded <span className="code">{fileName}</span>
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
            <p id="csv-help" className="muted" style={{ marginTop: 6, fontSize: 10.5 }}>
              Header names are flexible (e.g. <span className="code">stock</span> or <span className="code">current_stock</span>).
              Dates must be <span className="code">YYYY-MM-DD</span>.
            </p>

            {kind === 'products' && (
              <div style={{ marginTop: 13 }}>
                <span className="field-label" style={{ display: 'block', marginBottom: 6 }}>
                  When a SKU already exists
                </span>
                <Segmented
                  label="Duplicate handling"
                  value={onDuplicate}
                  onChange={setOnDuplicate}
                  options={[
                    { value: 'skip', label: 'Skip it' },
                    { value: 'update', label: 'Update it' },
                  ]}
                />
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
            {busy && (
              <Alert
                className="import-processing"
                variant="processing"
                compact
                title={busy === 'preview' ? 'Validating rows' : 'Writing to the database'}
                description={busy === 'preview'
                  ? 'Checking every row against the import rules…'
                  : 'Importing in one transaction after backing up the database…'}
              />
            )}
          </Section>
        </div>

        <aside className="import-aside">
          <Section title="Safety first" note="What happens when you import" icon="info">
            <ul className="check-list">
              <li><Icon name="check" size={13} /> Every row is parsed and validated.</li>
              <li><Icon name="check" size={13} /> Invalid rows are reported with their CSV row number.</li>
              <li><Icon name="check" size={13} /> The database is copied to <span className="code">data/backups/</span> first.</li>
              <li><Icon name="check" size={13} /> Writes run in one transaction — all or nothing.</li>
              <li><Icon name="check" size={13} /> The agent is never involved: this is deterministic code.</li>
            </ul>
          </Section>

          {error && (
            <Alert
              variant="critical"
              title="Import could not be completed"
              description={error}
            />
          )}

          {result && (
            <Section title="Import complete" icon="check" className="import-result-card">
              <Alert
                variant="success"
                title="Import completed"
                description={`${result.inserted} ${kind === 'products' ? 'product' : 'sale'} record${result.inserted === 1 ? '' : 's'} inserted${result.updated > 0 ? ` · ${result.updated} updated` : ''}${result.skipped > 0 ? ` · ${result.skipped} skipped` : ''}.`}
                dismissible
                onDismiss={() => setState((s) => ({ ...s, result: null }))}
                action={onNavigate ? <AlertAction onClick={() => onNavigate('products')}>View products</AlertAction> : null}
              >
                {result.unknown_skus?.length > 0 && (
                  <div className="alert-meta">
                    Unknown SKUs skipped: <span className="code">{result.unknown_skus.slice(0, 12).join(', ')}</span>
                    {result.unknown_skus.length > 12 ? '…' : ''}
                  </div>
                )}
                {result.backup && (
                  <div className="alert-meta">
                    Backup saved: <span className="code">{result.backup}</span>
                  </div>
                )}
              </Alert>
            </Section>
          )}
        </aside>
      </div>

      {preview && (
        <>
          <MetricGrid>
            <MetricCard label="Valid rows" value={preview.summary.valid} hint="Ready to import" icon="check" tone="ok" />
            <MetricCard label="New records" value={preview.summary.new} hint={kind === 'products' ? 'New SKUs' : 'Matched SKUs'} icon="plus" />
            <MetricCard
              label={kind === 'products' ? 'Already exist' : 'Unknown SKU'}
              value={preview.summary.existing}
              hint={kind === 'products' ? `Will ${onDuplicate === 'update' ? 'update' : 'skip'}` : 'Will be skipped'}
              icon="database"
              tone="info"
            />
            <MetricCard
              label="Row errors"
              value={preview.summary.errors}
              hint="Must be fixed first"
              icon="alert"
              tone={preview.summary.errors ? 'danger' : 'ok'}
            />
          </MetricGrid>

          <Section title="Validation errors" note={`${preview.errors.length} found`} icon="alert">
            {preview.errors.length === 0 ? (
              <Alert
                variant="success"
                compact
                title="Every row passed validation"
                description="No errors were found. The rows are ready to import."
              />
            ) : (
              <>
                <Alert
                  variant="warning"
                  compact
                  title={`${preview.errors.length} validation issue${preview.errors.length === 1 ? '' : 's'}`}
                  description="Fix the rows below before importing."
                />
                <div className="error-list">
                  {preview.errors.map((err, i) => (
                    <div className="error-item" key={i}>
                      <span className="row-no">{err.row ? `row ${err.row}` : 'file'}</span>
                      <span><strong>{err.field}:</strong> {err.message}</span>
                    </div>
                  ))}
                </div>
              </>
            )}
          </Section>

          <Section
            title="Data preview"
            note={`First ${previewRows.length} of ${preview.rows.length} valid row(s)`}
            icon="file"
            flush
          >
            <DataTable columns={previewColumns} rows={previewRows} rowKey={(r) => `${r._row}-${r.sku}`} />
          </Section>
        </>
      )}

      <FooterNote>
        Imports are idempotent-safe: re-importing the same file with “Skip” leaves existing products untouched.
        Restore a backup from <span className="code">data/backups/</span> if an import needs to be rolled back.
      </FooterNote>
    </div>
  );
}
