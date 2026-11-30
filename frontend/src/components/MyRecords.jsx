import { useCallback, useEffect, useState } from 'react';
import {
  deleteActivity,
  deleteExpense,
  deleteRecord,
  listActivities,
  listExpenses,
  listFarmers,
  listRecords,
  saveActivity,
  saveExpense,
  saveRecord,
} from '../api/fertilizer.js';

const CATEGORIES = ['fertilizer', 'pesticide', 'seeds', 'labour', 'tractor', 'irrigation', 'other'];
const ACTIVITIES = ['sowing', 'watering', 'spraying', 'harvesting', 'fertilizing', 'weeding', 'ploughing', 'other'];

const blankFertilizer = (farmer = '') => ({
  farmer_id: farmer,
  crop_name: '',
  land_area: '',
  land_unit: 'acre',
  fertilizer_name: '',
  fertilizer_type: '',
  quantity: '',
  quantity_unit: 'kg',
  price_per_unit: '',
  application_date: new Date().toISOString().slice(0, 10),
  notes: '',
});

const blankFilters = {
  category: '',
  activity_type: '',
  crop: '',
  fertilizer: '',
  village: '',
  date_from: '',
  date_to: '',
};

export default function MyRecords({ t, onChanged }) {
  const [tab, setTab] = useState('expenses');
  const [expenses, setExpenses] = useState([]);
  const [activities, setActivities] = useState([]);
  const [records, setRecords] = useState([]);
  const [farmers, setFarmers] = useState([]);
  const [filters, setFilters] = useState(blankFilters);

  const [editingId, setEditingId] = useState(null);
  const [editingKind, setEditingKind] = useState(null);
  const [fertForm, setFertForm] = useState(blankFertilizer());
  const [expForm, setExpForm] = useState(null);
  const [actForm, setActForm] = useState(null);

  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setBusy(true);
    try {
      const [eRes, aRes, rRes, fRes] = await Promise.all([
        listExpenses({
          category: filters.category,
          crop: filters.crop,
          village: filters.village,
          date_from: filters.date_from,
          date_to: filters.date_to,
        }),
        listActivities({
          activity_type: filters.activity_type,
          crop: filters.crop,
          village: filters.village,
          date_from: filters.date_from,
          date_to: filters.date_to,
        }),
        listRecords({
          crop: filters.crop,
          fertilizer: filters.fertilizer,
          village: filters.village,
          date_from: filters.date_from,
          date_to: filters.date_to,
        }),
        listFarmers(),
      ]);
      setExpenses(eRes.expenses || []);
      setActivities(aRes.activities || []);
      setRecords(rRes.records || []);
      setFarmers(fRes.farmers || []);
      setError('');
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }, [filters]);

  useEffect(() => {
    load();
  }, [load]);

  const clearEdit = () => {
    setEditingId(null);
    setEditingKind(null);
    setExpForm(null);
    setActForm(null);
  };

  const switchTab = (nextTab) => {
    clearEdit();
    setMessage('');
    setError('');
    setTab(nextTab);
  };

  const startEditExpense = (item) => {
    setEditingKind('expense');
    setEditingId(item.id);
    setMessage('');
    setError('');
    setExpForm({
      farmer_id: item.farmer_id || '',
      farmer_name: item.farmer_name || '',
      village: item.village || '',
      crop_name: item.crop_name || '',
      land_area: item.land_area ?? '',
      land_unit: item.land_unit || 'acre',
      category: item.category || 'other',
      item_name: item.item_name || '',
      quantity: item.quantity ?? '',
      quantity_unit: item.quantity_unit || '',
      unit_price: item.unit_price ?? '',
      total_cost: item.total_cost ?? '',
      expense_date: item.expense_date,
      notes: item.notes || '',
      source_text: item.source_text || '',
    });
  };

  const updateExpField = (key, value) => {
    setExpForm((current) => {
      const next = { ...current, [key]: value };
      if ((key === 'quantity' || key === 'unit_price') && next.quantity !== '' && next.unit_price !== '') {
        const q = Number(next.quantity);
        const p = Number(next.unit_price);
        if (Number.isFinite(q) && Number.isFinite(p) && q > 0 && p >= 0) {
          next.total_cost = (q * p).toFixed(2);
        }
      }
      return next;
    });
  };

  const submitExpenseEdit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    setMessage('');
    try {
      const payload = {
        farmer_id: expForm.farmer_id || null,
        farmer_name: expForm.farmer_name.trim() || null,
        village: expForm.village.trim() || null,
        crop_name: expForm.crop_name.trim() || null,
        land_area: expForm.land_area === '' ? null : Number(expForm.land_area),
        land_unit: expForm.land_unit || 'acre',
        category: expForm.category,
        item_name: expForm.item_name.trim(),
        quantity: expForm.quantity === '' ? null : Number(expForm.quantity),
        quantity_unit: expForm.quantity_unit.trim() || null,
        unit_price: expForm.unit_price === '' ? null : Number(expForm.unit_price),
        total_cost: expForm.total_cost === '' ? null : Number(expForm.total_cost),
        expense_date: expForm.expense_date,
        notes: expForm.notes.trim() || null,
        source_text: expForm.source_text.trim() || null,
      };
      await saveExpense(payload, editingId);
      clearEdit();
      setMessage(t.saved);
      await load();
      onChanged?.();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const removeExpense = async (item) => {
    if (!window.confirm(t.confirmDelete)) return;
    setError('');
    setMessage('');
    try {
      await deleteExpense(item.id);
      setMessage(t.deleted);
      await load();
      onChanged?.();
    } catch (err) {
      setError(err.message);
    }
  };

  const startEditActivity = (item) => {
    setEditingKind('activity');
    setEditingId(item.id);
    setMessage('');
    setError('');
    setActForm({
      farmer_id: item.farmer_id || '',
      farmer_name: item.farmer_name || '',
      village: item.village || '',
      crop_name: item.crop_name || '',
      land_area: item.land_area ?? '',
      land_unit: item.land_unit || 'acre',
      activity_type: item.activity_type || 'other',
      activity_date: item.activity_date,
      details: item.details || '',
      cost: item.cost ?? '0',
      notes: item.notes || '',
      source_text: item.source_text || '',
    });
  };

  const submitActivityEdit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    setMessage('');
    try {
      const payload = {
        farmer_id: actForm.farmer_id || null,
        farmer_name: actForm.farmer_name.trim() || null,
        village: actForm.village.trim() || null,
        crop_name: actForm.crop_name.trim(),
        land_area: actForm.land_area === '' ? null : Number(actForm.land_area),
        land_unit: actForm.land_unit || 'acre',
        activity_type: actForm.activity_type,
        activity_date: actForm.activity_date,
        details: actForm.details.trim() || null,
        cost: actForm.cost === '' ? 0 : Number(actForm.cost),
        notes: actForm.notes.trim() || null,
        source_text: actForm.source_text.trim() || null,
      };
      await saveActivity(payload, editingId);
      clearEdit();
      setMessage(t.saved);
      await load();
      onChanged?.();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const removeActivity = async (item) => {
    if (!window.confirm(t.confirmDelete)) return;
    setError('');
    setMessage('');
    try {
      await deleteActivity(item.id);
      setMessage(t.deleted);
      await load();
      onChanged?.();
    } catch (err) {
      setError(err.message);
    }
  };

  const startEditFertilizer = (record) => {
    setEditingKind('fertilizer');
    setEditingId(record.id);
    setMessage('');
    setError('');
    setFertForm({
      farmer_id: record.farmer_id,
      crop_name: record.crop_name,
      land_area: record.land_area,
      land_unit: record.land_unit,
      fertilizer_name: record.fertilizer_name,
      fertilizer_type: record.fertilizer_type,
      quantity: record.quantity,
      quantity_unit: record.quantity_unit,
      price_per_unit: record.price_per_unit,
      application_date: record.application_date,
      notes: record.notes || '',
    });
  };

  const changeFert = (key, val) => setFertForm((x) => ({ ...x, [key]: val }));

  async function submitFertilizerEdit(e) {
    e.preventDefault();
    setBusy(true);
    setError('');
    setMessage('');
    try {
      await saveRecord(
        {
          ...fertForm,
          land_area: Number(fertForm.land_area),
          quantity: Number(fertForm.quantity),
          price_per_unit: Number(fertForm.price_per_unit),
        },
        editingId,
      );
      clearEdit();
      setMessage(t.saved);
      await load();
      onChanged?.();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function removeFertilizer(record) {
    if (!window.confirm(t.confirmDelete)) return;
    setError('');
    setMessage('');
    try {
      await deleteRecord(record.id);
      setMessage(t.deleted);
      await load();
      onChanged?.();
    } catch (err) {
      setError(err.message);
    }
  }

  const totalExpenseCost = expenses.reduce((sum, r) => sum + Number(r.total_cost || 0), 0);
  const totalActivityCost = activities.reduce((sum, r) => sum + Number(r.cost || 0), 0);
  const totalFertCost = records.reduce((sum, r) => sum + Number(r.total_expense || 0), 0);
  const unitTotals = records.reduce(
    (sum, r) => ({ ...sum, [r.quantity_unit]: (sum[r.quantity_unit] || 0) + Number(r.quantity) }),
    {},
  );

  return (
    <section className="data-page">
      <h2>{t.navRecords}</h2>

      <div className="module-nav" role="tablist" aria-label={t.navRecords}>
        {[
          ['expenses', t.expenseRecordsTab || 'All Farming Expenses'],
          ['activities', t.activitiesTab || 'Field Activities'],
          ['fertilizer', t.fertilizerLegacyTab || 'Fertilizer Tracker Log'],
        ].map(([id, label]) => (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={tab === id}
            className={tab === id ? 'module-nav__active' : ''}
            onClick={() => switchTab(id)}
          >
            {label}
          </button>
        ))}
      </div>

      <div className="filter-card">
        {tab === 'expenses' && (
          <label>
            {t.category || 'Category'}
            <select value={filters.category} onChange={(e) => setFilters({ ...filters, category: e.target.value })}>
              <option value="">{t.allCategories || 'All categories'}</option>
              {CATEGORIES.map((cat) => (
                <option key={cat} value={cat}>{t.categories?.[cat] || cat}</option>
              ))}
            </select>
          </label>
        )}
        {tab === 'activities' && (
          <label>
            {t.activityType || 'Activity type'}
            <select value={filters.activity_type} onChange={(e) => setFilters({ ...filters, activity_type: e.target.value })}>
              <option value="">{t.allActivities || 'All activities'}</option>
              {ACTIVITIES.map((act) => (
                <option key={act} value={act}>{t.activities?.[act] || act}</option>
              ))}
            </select>
          </label>
        )}
        <label>{t.crop}<input value={filters.crop} onChange={(e) => setFilters({ ...filters, crop: e.target.value })} /></label>
        {tab === 'fertilizer' && (
          <label>{t.fertilizer}<input value={filters.fertilizer} onChange={(e) => setFilters({ ...filters, fertilizer: e.target.value })} /></label>
        )}
        <label>{t.village}<input value={filters.village} onChange={(e) => setFilters({ ...filters, village: e.target.value })} /></label>
        <label>{t.from}<input type="date" value={filters.date_from} onChange={(e) => setFilters({ ...filters, date_from: e.target.value })} /></label>
        <label>{t.to}<input type="date" value={filters.date_to} onChange={(e) => setFilters({ ...filters, date_to: e.target.value })} /></label>
        <button type="button" className="secondary-button" onClick={() => setFilters(blankFilters)}>{t.clearFilters}</button>
      </div>

      {tab === 'expenses' && (
        <div className="record-totals">
          <strong>{t.expense}: ₹{totalExpenseCost.toFixed(2)}</strong>
          <strong>{t.expensesHeading || 'Expenses'}: {expenses.length}</strong>
        </div>
      )}
      {tab === 'activities' && (
        <div className="record-totals">
          <strong>{t.expense}: ₹{totalActivityCost.toFixed(2)}</strong>
          <strong>{t.activitiesHeading || 'Field activities'}: {activities.length}</strong>
        </div>
      )}
      {tab === 'fertilizer' && (
        <div className="record-totals">
          <strong>{t.expense}: ₹{totalFertCost.toFixed(2)}</strong>
          {Object.entries(unitTotals).map(([unit, quantity]) => (
            <strong key={unit}>{t.totalQuantity}: {quantity} {t[unit]}</strong>
          ))}
        </div>
      )}

      {editingKind === 'expense' && expForm && (
        <form className="data-card edit-form" onSubmit={submitExpenseEdit}>
          <h3>{t.update}</h3>
          <div className="form-row">
            <label>
              {t.category || 'Category'}
              <select value={expForm.category} onChange={(e) => updateExpField('category', e.target.value)}>
                {CATEGORIES.map((cat) => <option key={cat} value={cat}>{t.categories?.[cat] || cat}</option>)}
              </select>
            </label>
            <label>{t.itemName || 'Item'}<input required value={expForm.item_name} onChange={(e) => updateExpField('item_name', e.target.value)} /></label>
            <label>{t.quantity}<input type="number" min="0.01" step="0.01" value={expForm.quantity} onChange={(e) => updateExpField('quantity', e.target.value)} /></label>
            <label>{t.quantityUnit}<input value={expForm.quantity_unit} onChange={(e) => updateExpField('quantity_unit', e.target.value)} /></label>
            <label>{t.unitPrice || t.price}<input type="number" min="0" step="0.01" value={expForm.unit_price} onChange={(e) => updateExpField('unit_price', e.target.value)} /></label>
            <label>{t.totalCost || t.expense}<input required type="number" min="0" step="0.01" value={expForm.total_cost} onChange={(e) => updateExpField('total_cost', e.target.value)} /></label>
            <label>{t.crop}<input value={expForm.crop_name} onChange={(e) => updateExpField('crop_name', e.target.value)} /></label>
            <label>{t.landArea}<input type="number" min="0.01" step="0.01" value={expForm.land_area} onChange={(e) => updateExpField('land_area', e.target.value)} /></label>
            <label>
              {t.landUnit}
              <select value={expForm.land_unit} onChange={(e) => updateExpField('land_unit', e.target.value)}>
                <option value="acre">{t.acre}</option>
                <option value="hectare">{t.hectare}</option>
              </select>
            </label>
            <label>{t.name}<input value={expForm.farmer_name} onChange={(e) => updateExpField('farmer_name', e.target.value)} /></label>
            <label>{t.village}<input value={expForm.village} onChange={(e) => updateExpField('village', e.target.value)} /></label>
            <label>{t.date}<input required type="date" value={expForm.expense_date} onChange={(e) => updateExpField('expense_date', e.target.value)} /></label>
            <label>{t.notes}<input value={expForm.notes} onChange={(e) => updateExpField('notes', e.target.value)} /></label>
          </div>
          <button className="send-button" disabled={busy}>{t.update}</button>
          <button className="secondary-button" type="button" onClick={clearEdit}>{t.cancel}</button>
        </form>
      )}

      {editingKind === 'activity' && actForm && (
        <form className="data-card edit-form" onSubmit={submitActivityEdit}>
          <h3>{t.update}</h3>
          <div className="form-row">
            <label>
              {t.activityType || 'Activity type'}
              <select value={actForm.activity_type} onChange={(e) => setActForm({ ...actForm, activity_type: e.target.value })}>
                {ACTIVITIES.map((act) => <option key={act} value={act}>{t.activities?.[act] || act}</option>)}
              </select>
            </label>
            <label>{t.crop}<input required value={actForm.crop_name} onChange={(e) => setActForm({ ...actForm, crop_name: e.target.value })} /></label>
            <label>{t.date}<input required type="date" value={actForm.activity_date} onChange={(e) => setActForm({ ...actForm, activity_date: e.target.value })} /></label>
            <label>{t.costOptional || t.expense}<input type="number" min="0" step="0.01" value={actForm.cost} onChange={(e) => setActForm({ ...actForm, cost: e.target.value })} /></label>
            <label>{t.landArea}<input type="number" min="0.01" step="0.01" value={actForm.land_area} onChange={(e) => setActForm({ ...actForm, land_area: e.target.value })} /></label>
            <label>
              {t.landUnit}
              <select value={actForm.land_unit} onChange={(e) => setActForm({ ...actForm, land_unit: e.target.value })}>
                <option value="acre">{t.acre}</option>
                <option value="hectare">{t.hectare}</option>
              </select>
            </label>
            <label>{t.name}<input value={actForm.farmer_name} onChange={(e) => setActForm({ ...actForm, farmer_name: e.target.value })} /></label>
            <label>{t.village}<input value={actForm.village} onChange={(e) => setActForm({ ...actForm, village: e.target.value })} /></label>
            <label>{t.details || 'Details'}<input value={actForm.details} onChange={(e) => setActForm({ ...actForm, details: e.target.value })} /></label>
            <label>{t.notes}<input value={actForm.notes} onChange={(e) => setActForm({ ...actForm, notes: e.target.value })} /></label>
          </div>
          <button className="send-button" disabled={busy}>{t.update}</button>
          <button className="secondary-button" type="button" onClick={clearEdit}>{t.cancel}</button>
        </form>
      )}

      {editingKind === 'fertilizer' && (
        <form className="data-card edit-form" onSubmit={submitFertilizerEdit}>
          <h3>{t.update}</h3>
          <div className="form-row">
            <label>
              {t.farmer}
              <select required value={fertForm.farmer_id} onChange={(e) => changeFert('farmer_id', e.target.value)}>
                {farmers.map((f) => <option key={f.id} value={f.id}>{f.name} · {f.village}</option>)}
              </select>
            </label>
            <label>{t.crop}<input required value={fertForm.crop_name} onChange={(e) => changeFert('crop_name', e.target.value)} /></label>
            <label>{t.landArea}<input required type="number" min="0.01" step="0.01" value={fertForm.land_area} onChange={(e) => changeFert('land_area', e.target.value)} /></label>
            <label>
              {t.landUnit}
              <select value={fertForm.land_unit} onChange={(e) => changeFert('land_unit', e.target.value)}>
                <option value="acre">{t.acre}</option>
                <option value="hectare">{t.hectare}</option>
              </select>
            </label>
            <label>{t.fertilizer}<input required value={fertForm.fertilizer_name} onChange={(e) => changeFert('fertilizer_name', e.target.value)} /></label>
            <label>{t.fertilizerType}<input required value={fertForm.fertilizer_type} onChange={(e) => changeFert('fertilizer_type', e.target.value)} /></label>
            <label>{t.quantity}<input required type="number" min="0.01" step="0.01" value={fertForm.quantity} onChange={(e) => changeFert('quantity', e.target.value)} /></label>
            <label>
              {t.quantityUnit}
              <select value={fertForm.quantity_unit} onChange={(e) => changeFert('quantity_unit', e.target.value)}>
                {['kg', 'litre', 'bag'].map((x) => <option key={x} value={x}>{t[x]}</option>)}
              </select>
            </label>
            <label>{t.price}<input required type="number" min="0" step="0.01" value={fertForm.price_per_unit} onChange={(e) => changeFert('price_per_unit', e.target.value)} /></label>
            <label>{t.date}<input required type="date" value={fertForm.application_date} onChange={(e) => changeFert('application_date', e.target.value)} /></label>
            <label>{t.notes}<input value={fertForm.notes} onChange={(e) => changeFert('notes', e.target.value)} /></label>
          </div>
          <button className="send-button" disabled={busy}>{t.update}</button>
          <button className="secondary-button" type="button" onClick={clearEdit}>{t.cancel}</button>
        </form>
      )}

      {message && <p role="status" className="success-note">{message}</p>}
      {error && <p role="alert" className="chat-error">{error}</p>}

      {tab === 'expenses' && (
        busy && !expenses.length ? <p>{t.loading}</p> : expenses.length === 0 ? <p className="history-empty">{t.noExpenseRecords || t.noRecords}</p> : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>{[t.category || 'Category', t.itemName || 'Item', t.crop, t.farmer, t.quantity, t.expense, t.date, t.notes, ''].map((x, i) => <th key={i}>{x}</th>)}</tr>
              </thead>
              <tbody>
                {expenses.map((item) => (
                  <tr key={item.id}>
                    <td>{t.categories?.[item.category] || item.category}</td>
                    <td>{item.item_name}</td>
                    <td>
                      {item.crop_name || '—'}
                      {item.land_area != null && <small>{item.land_area} {t[item.land_unit] || item.land_unit}</small>}
                    </td>
                    <td>
                      {item.farmer_name || '—'}
                      {item.village && <small>{item.village}</small>}
                    </td>
                    <td>{item.quantity != null ? `${item.quantity} ${t[item.quantity_unit] || item.quantity_unit || ''}`.trim() : '—'}</td>
                    <td>₹{Number(item.total_cost).toFixed(2)}</td>
                    <td>{item.expense_date}</td>
                    <td>{item.notes || '—'}</td>
                    <td className="row-actions">
                      <button type="button" onClick={() => startEditExpense(item)}>{t.edit}</button>
                      <button type="button" onClick={() => removeExpense(item)}>{t.delete}</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )
      )}

      {tab === 'activities' && (
        busy && !activities.length ? <p>{t.loading}</p> : activities.length === 0 ? <p className="history-empty">{t.noActivityRecords || t.noRecords}</p> : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>{[t.activityType || 'Activity', t.crop, t.farmer, t.details || 'Details', t.expense, t.date, t.notes, ''].map((x, i) => <th key={i}>{x}</th>)}</tr>
              </thead>
              <tbody>
                {activities.map((item) => (
                  <tr key={item.id}>
                    <td>{t.activities?.[item.activity_type] || item.activity_type}</td>
                    <td>
                      {item.crop_name}
                      {item.land_area != null && <small>{item.land_area} {t[item.land_unit] || item.land_unit}</small>}
                    </td>
                    <td>
                      {item.farmer_name || '—'}
                      {item.village && <small>{item.village}</small>}
                    </td>
                    <td>{item.details || '—'}</td>
                    <td>₹{Number(item.cost).toFixed(2)}</td>
                    <td>{item.activity_date}</td>
                    <td>{item.notes || '—'}</td>
                    <td className="row-actions">
                      <button type="button" onClick={() => startEditActivity(item)}>{t.edit}</button>
                      <button type="button" onClick={() => removeActivity(item)}>{t.delete}</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )
      )}

      {tab === 'fertilizer' && (
        busy && !records.length ? <p>{t.loading}</p> : records.length === 0 ? <p className="history-empty">{t.noRecords}</p> : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>{[t.farmer, t.village, t.crop, t.fertilizer, t.quantity, t.expense, t.date, t.notes, ''].map((x, i) => <th key={i}>{x}</th>)}</tr>
              </thead>
              <tbody>
                {records.map((r) => (
                  <tr key={r.id}>
                    <td>{r.farmer_name}</td>
                    <td>{r.village}, {r.district}</td>
                    <td>{r.crop_name}<small>{r.land_area} {t[r.land_unit]}</small></td>
                    <td>{r.fertilizer_name}<small>{r.fertilizer_type}</small></td>
                    <td>{r.quantity} {t[r.quantity_unit]}</td>
                    <td>₹{Number(r.total_expense).toFixed(2)}</td>
                    <td>{r.application_date}</td>
                    <td>{r.notes || '—'}</td>
                    <td className="row-actions">
                      <button type="button" onClick={() => startEditFertilizer(r)}>{t.edit}</button>
                      <button type="button" onClick={() => removeFertilizer(r)}>{t.delete}</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )
      )}
    </section>
  );
}
