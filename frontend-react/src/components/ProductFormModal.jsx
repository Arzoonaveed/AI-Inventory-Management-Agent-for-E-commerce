import React from 'react';
import { api } from '../api';
import { Modal } from './Primitives.jsx';
import { Alert } from './UI.jsx';

const EMPTY = {
  sku: '',
  name: '',
  category: '',
  price: '',
  cost: '',
  min_stock_threshold: 20,
  supplier: '',
  current_stock: 0,
};

export default function ProductFormModal({ product, onClose, onSaved }) {
  const editing = Boolean(product?.product_id);
  const [form, setForm] = React.useState(() => ({ ...EMPTY, ...(product || {}) }));
  const [state, setState] = React.useState({ busy: false, error: '' });

  const set = (key) => (event) => setForm((prev) => ({ ...prev, [key]: event.target.value }));

  const submit = async (event) => {
    event.preventDefault();
    setState({ busy: true, error: '' });
    try {
      const saved = await api.saveProduct({
        sku: form.sku.trim(),
        name: form.name.trim(),
        category: form.category.trim(),
        price: Number(form.price) || 0,
        cost: Number(form.cost) || 0,
        min_stock_threshold: Number(form.min_stock_threshold) || 0,
        supplier: (form.supplier || '').trim(),
        current_stock: Number(form.current_stock) || 0,
      }, editing ? product.product_id : undefined);
      onSaved?.(saved);
    } catch (err) {
      setState({ busy: false, error: err.message });
    }
  };

  return (
    <Modal title={editing ? `Edit ${product.name}` : 'Add product'} onClose={onClose}>
      <div className="premium product-form">
        {state.error && (
          <Alert variant="critical" compact title="Could not save the product" description={state.error} />
        )}
        <form onSubmit={submit}>
          <div className="product-form-grid">
            <label className="field">
              <span className="field-label">SKU</span>
              <input className="input" value={form.sku} onChange={set('sku')} required autoFocus={!editing} />
            </label>
            <label className="field">
              <span className="field-label">Product name</span>
              <input className="input" value={form.name} onChange={set('name')} required />
            </label>
            <label className="field">
              <span className="field-label">Category</span>
              <input className="input" value={form.category} onChange={set('category')} required />
            </label>
            <label className="field">
              <span className="field-label">Supplier</span>
              <input className="input" value={form.supplier || ''} onChange={set('supplier')} />
            </label>
            <label className="field">
              <span className="field-label">Selling price</span>
              <input className="input" type="number" min="0" step="0.01" value={form.price} onChange={set('price')} required />
            </label>
            <label className="field">
              <span className="field-label">Unit cost</span>
              <input className="input" type="number" min="0" step="0.01" value={form.cost} onChange={set('cost')} />
            </label>
            <label className="field">
              <span className="field-label">Minimum stock threshold</span>
              <input className="input" type="number" min="0" step="1" value={form.min_stock_threshold} onChange={set('min_stock_threshold')} />
            </label>
            <label className="field">
              <span className="field-label">Current stock</span>
              <input className="input" type="number" min="0" step="1" value={form.current_stock} onChange={set('current_stock')} />
            </label>
          </div>
          <p className="muted product-form-note">
            Saving writes the product and its inventory row together. SKUs must stay unique.
          </p>
          <div className="product-form-actions">
            <button type="button" className="btn ghost" onClick={onClose} disabled={state.busy}>Cancel</button>
            <button type="submit" className="btn primary" disabled={state.busy}>
              {state.busy ? 'Saving…' : editing ? 'Save changes' : 'Add product'}
            </button>
          </div>
        </form>
      </div>
    </Modal>
  );
}
