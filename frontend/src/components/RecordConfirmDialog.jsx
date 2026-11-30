import { useEffect, useId, useRef, useState } from 'react';
import { listFarmers } from '../api/fertilizer.js';

const CATEGORIES = ['fertilizer', 'pesticide', 'seeds', 'labour', 'tractor', 'irrigation', 'other'];
const ACTIVITIES = ['sowing', 'watering', 'spraying', 'harvesting', 'fertilizing', 'weeding', 'ploughing', 'other'];

function todayIso() {
  return new Date().toISOString().slice(0, 10);
}

function emptyExpense() {
  return {
    farmer_id: '',
    farmer_name: '',
    village: '',
    crop_name: '',
    land_area: '',
    land_unit: 'acre',
    category: 'fertilizer',
    item_name: '',
    quantity: '',
    quantity_unit: 'bag',
    unit_price: '',
    total_cost: '',
    expense_date: todayIso(),
    notes: '',
    source_text: '',
  };
}

function emptyActivity() {
  return {
    farmer_id: '',
    farmer_name: '',
    village: '',
    crop_name: '',
    land_area: '',
    land_unit: 'acre',
    activity_type: 'sowing',
    activity_date: todayIso(),
    details: '',
    cost: '0',
    notes: '',
    source_text: '',
  };
}

function normalizeExpenseForForm(raw) {
  return {
    ...(raw.id ? { id: raw.id } : {}),
    farmer_id: raw.farmer_id || '',
    farmer_name: raw.farmer_name || '',
    village: raw.village || '',
    crop_name: raw.crop_name || '',
    land_area: raw.land_area ?? '',
    land_unit: raw.land_unit || 'acre',
    category: raw.category || 'other',
    item_name: raw.item_name || '',
    quantity: raw.quantity ?? '',
    quantity_unit: raw.quantity_unit || '',
    unit_price: raw.unit_price ?? '',
    total_cost: raw.total_cost ?? '',
    expense_date: raw.expense_date || todayIso(),
    notes: raw.notes || '',
    source_text: raw.source_text || '',
  };
}

function normalizeActivityForForm(raw) {
  return {
    ...(raw.id ? { id: raw.id } : {}),
    farmer_id: raw.farmer_id || '',
    farmer_name: raw.farmer_name || '',
    village: raw.village || '',
    crop_name: raw.crop_name || '',
    land_area: raw.land_area ?? '',
    land_unit: raw.land_unit || 'acre',
    activity_type: raw.activity_type || 'other',
    activity_date: raw.activity_date || todayIso(),
    details: raw.details || '',
    cost: raw.cost ?? '0',
    notes: raw.notes || '',
    source_text: raw.source_text || '',
  };
}

export default function RecordConfirmDialog({ draft, t, onConfirm, onCancel }) {
  const dialogRef = useRef(null);
  const titleId = useId();
  const [expenses, setExpenses] = useState([]);
  const [activities, setActivities] = useState([]);
  const [farmers, setFarmers] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (draft) {
      setExpenses((draft.expenses || []).map(normalizeExpenseForForm));
      setActivities((draft.activities || []).map(normalizeActivityForForm));
      setError('');
      setBusy(false);
      listFarmers().then((res) => setFarmers(res.farmers || [])).catch(() => {});
      if (!dialog.open) dialog.showModal();
    } else if (dialog.open) {
      dialog.close();
    }
  }, [draft]);

  const handleDialogCancel = (event) => {
    event.preventDefault();
    if (!busy) onCancel();
  };

  const updateExpense = (index, key, value) => {
    setExpenses((current) =>
      current.map((item, idx) => {
        if (idx !== index) return item;
        const next = { ...item, [key]: value };
        if (key === 'farmer_id' && value) {
          const found = farmers.find((f) => f.id === value);
          if (found) {
            next.farmer_name = found.name;
            next.village = found.village;
          }
        }
        if ((key === 'quantity' || key === 'unit_price') && next.quantity !== '' && next.unit_price !== '') {
          const q = Number(next.quantity);
          const p = Number(next.unit_price);
          if (Number.isFinite(q) && Number.isFinite(p) && q > 0 && p >= 0) {
            next.total_cost = (q * p).toFixed(2);
          }
        }
        return next;
      }),
    );
  };

  const updateActivity = (index, key, value) => {
    setActivities((current) =>
      current.map((item, idx) => {
        if (idx !== index) return item;
        const next = { ...item, [key]: value };
        if (key === 'farmer_id' && value) {
          const found = farmers.find((f) => f.id === value);
          if (found) {
            next.farmer_name = found.name;
            next.village = found.village;
          }
        }
        return next;
      }),
    );
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    setError('');
    if (expenses.length === 0 && activities.length === 0) {
      setError('Add at least one expense or activity to save.');
      return;
    }

    const preparedExpenses = [];
    for (const item of expenses) {
      const total = item.total_cost === '' ? null : Number(item.total_cost);
      const quantity = item.quantity === '' ? null : Number(item.quantity);
      const unitPrice = item.unit_price === '' ? null : Number(item.unit_price);
      const landArea = item.land_area === '' ? null : Number(item.land_area);
      if (!item.item_name.trim()) {
        setError('Item name is required for every expense.');
        return;
      }
      if (total === null && (quantity === null || unitPrice === null)) {
        setError('Enter a total cost (or quantity and unit price) for every expense.');
        return;
      }
      if ((total !== null && total < 0) || (quantity !== null && quantity <= 0) || (unitPrice !== null && unitPrice < 0) || (landArea !== null && landArea <= 0)) {
        setError('Quantities and land area must be positive; costs must be zero or greater.');
        return;
      }
      preparedExpenses.push({
        ...(item.id ? { id: item.id } : {}),
        farmer_id: item.farmer_id || null,
        farmer_name: item.farmer_name.trim() || null,
        village: item.village.trim() || null,
        crop_name: item.crop_name.trim() || null,
        land_area: landArea,
        land_unit: item.land_unit || 'acre',
        category: item.category,
        item_name: item.item_name.trim(),
        quantity,
        quantity_unit: item.quantity_unit.trim() || null,
        unit_price: unitPrice,
        total_cost: total,
        expense_date: item.expense_date,
        notes: item.notes.trim() || null,
        source_text: item.source_text.trim() || null,
      });
    }

    const preparedActivities = [];
    for (const item of activities) {
      const landArea = item.land_area === '' ? null : Number(item.land_area);
      const cost = item.cost === '' ? 0 : Number(item.cost);
      if (!item.crop_name.trim()) {
        setError('Crop name is required for every field activity.');
        return;
      }
      if ((landArea !== null && landArea <= 0) || cost < 0) {
        setError('Land area must be positive and cost must be zero or greater.');
        return;
      }
      preparedActivities.push({
        ...(item.id ? { id: item.id } : {}),
        farmer_id: item.farmer_id || null,
        farmer_name: item.farmer_name.trim() || null,
        village: item.village.trim() || null,
        crop_name: item.crop_name.trim(),
        land_area: landArea,
        land_unit: item.land_unit || 'acre',
        activity_type: item.activity_type,
        activity_date: item.activity_date,
        details: item.details.trim() || null,
        cost,
        notes: item.notes.trim() || null,
        source_text: item.source_text.trim() || null,
      });
    }

    setBusy(true);
    try {
      await onConfirm({
        mode: draft?.mode || 'create',
        expenses: preparedExpenses,
        activities: preparedActivities,
      });
    } catch (failure) {
      setError(failure.message || 'Could not save the record. Please review and try again.');
    } finally {
      setBusy(false);
    }
  };

  const isEditMode = draft?.mode === 'edit';

  return (
    <dialog ref={dialogRef} className="confirm-dialog" aria-labelledby={titleId} onCancel={handleDialogCancel}>
      <form className="confirm-dialog__form" onSubmit={handleSubmit}>
        <header className="confirm-dialog__header">
          <h1 id={titleId}>{isEditMode ? t.confirmEditTitle : t.confirmSaveTitle}</h1>
          <button type="button" className="text-button" onClick={onCancel} disabled={busy}>
            {t.cancel}
          </button>
        </header>

        {error && <p className="chat-error" role="alert">{error}</p>}

        {expenses.length > 0 && (
          <section className="confirm-section">
            <h3>{t.expensesHeading}</h3>
            {expenses.map((item, idx) => (
              <fieldset key={`exp-${idx}`} className="confirm-fieldset">
                <legend>{t.expensesHeading} #{idx + 1}</legend>
                <div className="form-row">
                  <label htmlFor={`exp-cat-${idx}`}>
                    {t.category}
                    <select id={`exp-cat-${idx}`} value={item.category} onChange={(e) => updateExpense(idx, 'category', e.target.value)}>
                      {CATEGORIES.map((cat) => <option key={cat} value={cat}>{t.categories[cat]}</option>)}
                    </select>
                  </label>
                  <label htmlFor={`exp-item-${idx}`}>
                    {t.itemName}
                    <input id={`exp-item-${idx}`} required value={item.item_name} onChange={(e) => updateExpense(idx, 'item_name', e.target.value)} />
                  </label>
                </div>
                <div className="form-row">
                  <label htmlFor={`exp-qty-${idx}`}>
                    {t.quantity}
                    <input id={`exp-qty-${idx}`} type="number" min="0.01" step="0.01" value={item.quantity} onChange={(e) => updateExpense(idx, 'quantity', e.target.value)} />
                  </label>
                  <label htmlFor={`exp-unit-${idx}`}>
                    {t.quantityUnit}
                    <input id={`exp-unit-${idx}`} value={item.quantity_unit} placeholder="bag / kg / litre" onChange={(e) => updateExpense(idx, 'quantity_unit', e.target.value)} />
                  </label>
                </div>
                <div className="form-row">
                  <label htmlFor={`exp-price-${idx}`}>
                    {t.unitPrice}
                    <input id={`exp-price-${idx}`} type="number" min="0" step="0.01" value={item.unit_price} onChange={(e) => updateExpense(idx, 'unit_price', e.target.value)} />
                  </label>
                  <label htmlFor={`exp-total-${idx}`}>
                    {t.totalCost}
                    <input id={`exp-total-${idx}`} required type="number" min="0" step="0.01" value={item.total_cost} onChange={(e) => updateExpense(idx, 'total_cost', e.target.value)} />
                  </label>
                </div>
                <div className="form-row">
                  <label htmlFor={`exp-crop-${idx}`}>
                    {t.crop}
                    <input id={`exp-crop-${idx}`} value={item.crop_name} onChange={(e) => updateExpense(idx, 'crop_name', e.target.value)} />
                  </label>
                  <label htmlFor={`exp-date-${idx}`}>
                    {t.date}
                    <input id={`exp-date-${idx}`} required type="date" value={item.expense_date} onChange={(e) => updateExpense(idx, 'expense_date', e.target.value)} />
                  </label>
                </div>
                <div className="form-row">
                  <label htmlFor={`exp-area-${idx}`}>
                    {t.landArea}
                    <input id={`exp-area-${idx}`} type="number" min="0.01" step="0.01" value={item.land_area} onChange={(e) => updateExpense(idx, 'land_area', e.target.value)} />
                  </label>
                  <label htmlFor={`exp-lunit-${idx}`}>
                    {t.landUnit}
                    <select id={`exp-lunit-${idx}`} value={item.land_unit} onChange={(e) => updateExpense(idx, 'land_unit', e.target.value)}>
                      <option value="acre">{t.acre}</option>
                      <option value="hectare">{t.hectare}</option>
                    </select>
                  </label>
                </div>
                <div className="form-row">
                  <label htmlFor={`exp-farmer-${idx}`}>
                    {t.name}
                    <input id={`exp-farmer-${idx}`} value={item.farmer_name} onChange={(e) => updateExpense(idx, 'farmer_name', e.target.value)} />
                  </label>
                  <label htmlFor={`exp-village-${idx}`}>
                    {t.village}
                    <input id={`exp-village-${idx}`} value={item.village} onChange={(e) => updateExpense(idx, 'village', e.target.value)} />
                  </label>
                </div>
                {farmers.length > 0 && (
                  <label htmlFor={`exp-farmer-sel-${idx}`}>
                    {t.selectSavedFarmer}
                    <select id={`exp-farmer-sel-${idx}`} value={item.farmer_id} onChange={(e) => updateExpense(idx, 'farmer_id', e.target.value)}>
                      <option value="">—</option>
                      {farmers.map((f) => <option key={f.id} value={f.id}>{f.name} · {f.village}</option>)}
                    </select>
                  </label>
                )}
                <label htmlFor={`exp-notes-${idx}`}>
                  {t.notes}
                  <input id={`exp-notes-${idx}`} value={item.notes} onChange={(e) => updateExpense(idx, 'notes', e.target.value)} />
                </label>
                {!isEditMode && expenses.length + activities.length > 1 && (
                  <button type="button" className="text-button" onClick={() => setExpenses((c) => c.filter((_, i) => i !== idx))}>
                    {t.removeRow}
                  </button>
                )}
              </fieldset>
            ))}
          </section>
        )}

        {activities.length > 0 && (
          <section className="confirm-section">
            <h3>{t.activitiesHeading}</h3>
            {activities.map((item, idx) => (
              <fieldset key={`act-${idx}`} className="confirm-fieldset">
                <legend>{t.activitiesHeading} #{idx + 1}</legend>
                <div className="form-row">
                  <label htmlFor={`act-type-${idx}`}>
                    {t.activityType}
                    <select id={`act-type-${idx}`} value={item.activity_type} onChange={(e) => updateActivity(idx, 'activity_type', e.target.value)}>
                      {ACTIVITIES.map((act) => <option key={act} value={act}>{t.activities[act]}</option>)}
                    </select>
                  </label>
                  <label htmlFor={`act-crop-${idx}`}>
                    {t.crop}
                    <input id={`act-crop-${idx}`} required value={item.crop_name} onChange={(e) => updateActivity(idx, 'crop_name', e.target.value)} />
                  </label>
                </div>
                <div className="form-row">
                  <label htmlFor={`act-date-${idx}`}>
                    {t.date}
                    <input id={`act-date-${idx}`} required type="date" value={item.activity_date} onChange={(e) => updateActivity(idx, 'activity_date', e.target.value)} />
                  </label>
                  <label htmlFor={`act-cost-${idx}`}>
                    {t.costOptional}
                    <input id={`act-cost-${idx}`} type="number" min="0" step="0.01" value={item.cost} onChange={(e) => updateActivity(idx, 'cost', e.target.value)} />
                  </label>
                </div>
                <div className="form-row">
                  <label htmlFor={`act-area-${idx}`}>
                    {t.landArea}
                    <input id={`act-area-${idx}`} type="number" min="0.01" step="0.01" value={item.land_area} onChange={(e) => updateActivity(idx, 'land_area', e.target.value)} />
                  </label>
                  <label htmlFor={`act-lunit-${idx}`}>
                    {t.landUnit}
                    <select id={`act-lunit-${idx}`} value={item.land_unit} onChange={(e) => updateActivity(idx, 'land_unit', e.target.value)}>
                      <option value="acre">{t.acre}</option>
                      <option value="hectare">{t.hectare}</option>
                    </select>
                  </label>
                </div>
                <div className="form-row">
                  <label htmlFor={`act-farmer-${idx}`}>
                    {t.name}
                    <input id={`act-farmer-${idx}`} value={item.farmer_name} onChange={(e) => updateActivity(idx, 'farmer_name', e.target.value)} />
                  </label>
                  <label htmlFor={`act-village-${idx}`}>
                    {t.village}
                    <input id={`act-village-${idx}`} value={item.village} onChange={(e) => updateActivity(idx, 'village', e.target.value)} />
                  </label>
                </div>
                <label htmlFor={`act-details-${idx}`}>
                  {t.details}
                  <input id={`act-details-${idx}`} value={item.details} onChange={(e) => updateActivity(idx, 'details', e.target.value)} />
                </label>
                {!isEditMode && expenses.length + activities.length > 1 && (
                  <button type="button" className="text-button" onClick={() => setActivities((c) => c.filter((_, i) => i !== idx))}>
                    {t.removeRow}
                  </button>
                )}
              </fieldset>
            ))}
          </section>
        )}

        {!isEditMode && (
          <div className="confirm-dialog__extras">
            <button type="button" className="secondary-button" onClick={() => setExpenses((c) => [...c, emptyExpense()])}>
              + {t.addExpenseRow}
            </button>
            <button type="button" className="secondary-button" onClick={() => setActivities((c) => [...c, emptyActivity()])}>
              + {t.addActivityRow}
            </button>
          </div>
        )}

        <footer className="confirm-dialog__actions">
          <button type="button" className="secondary-button" onClick={onCancel} disabled={busy}>
            {t.cancel}
          </button>
          <button type="submit" className="send-button" disabled={busy}>
            {busy ? t.savingRecord : t.confirmAndSave}
          </button>
        </footer>
      </form>
    </dialog>
  );
}
