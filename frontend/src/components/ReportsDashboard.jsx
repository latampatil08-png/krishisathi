import { useEffect, useState } from 'react';
import { getFarmingReport } from '../api/fertilizer.js';

const currency = (value) => `₹${Number(value || 0).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

const CATEGORY_LABELS = {
  fertilizer: 'fertilizer', pesticide: 'pesticide', seeds: 'seeds', labour: 'labour',
  tractor: 'tractor', irrigation: 'irrigation', other: 'other',
};

function Group({ title, rows, label, t }) {
  return <article className="report-card"><h3>{title}</h3>{rows.length === 0
    ? <p className="history-empty">{t.noRecords}</p>
    : <ul>{rows.map((row, index) => <li key={`${label(row)}-${index}`}><span>{label(row)}</span><strong>{currency(row.total_expense)}</strong></li>)}</ul>}
  </article>;
}

export default function ReportsDashboard({ t }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    getFarmingReport().then((report) => { if (active) setData(report); })
      .catch((failure) => { if (active) setError(failure.message); });
    return () => { active = false; };
  }, []);

  if (error) return <section className="data-page"><h2>{t.navDashboard}</h2><p role="alert" className="chat-error">{error}</p></section>;
  if (!data) return <section className="data-page"><p>{t.loading}</p></section>;

  const categories = new Map(data.category_breakdown.map((row) => [row.category, row.total_expense]));
  const labels = {
    totalInvestment: t.totalInvestment || 'Total farming investment',
    fertilizerExpenses: t.fertilizerExpenses || 'Fertilizer expenses',
    pesticideExpenses: t.pesticideExpenses || 'Pesticide expenses',
    labourExpenses: t.labourExpenses || 'Labour expenses',
    otherFieldExpenses: t.otherFieldExpenses || 'Other field expenses',
    investmentPerAcre: t.investmentPerAcre || 'Investment per acre',
    byCategory: t.byCategory || 'Expenses by category',
    byCrop: t.byCrop || 'Expenses by crop',
    monthly: t.monthly || 'Monthly expenses',
  };
  const monthlyRows = data.monthly_expense_reports.map((row) => ({ ...row, total_expense: row.total_expense }));
  const cropRows = data.crop_wise_expenses.map((row) => ({ ...row, total_expense: row.total_expense }));
  const categoryRows = Object.entries(CATEGORY_LABELS).map(([category, label]) => ({ category, total_expense: categories.get(category) || 0 }));

  return <section className="data-page">
    <h2>{t.navDashboard}</h2>
    <div className="stats-grid">
      <article><span>{labels.totalInvestment}</span><strong>{currency(data.total_farming_investment)}</strong></article>
      <article><span>{labels.fertilizerExpenses}</span><strong>{currency(data.fertilizer_expenses)}</strong></article>
      <article><span>{labels.pesticideExpenses}</span><strong>{currency(data.pesticide_expenses)}</strong></article>
      <article><span>{labels.labourExpenses}</span><strong>{currency(data.labour_expenses)}</strong></article>
      <article><span>{labels.otherFieldExpenses}</span><strong>{currency(data.other_field_expenses)}</strong></article>
      <article><span>{labels.investmentPerAcre}</span><strong>{data.total_investment_per_acre == null ? '—' : currency(data.total_investment_per_acre)}</strong></article>
    </div>
    <div className="report-grid">
      <Group title={labels.byCategory} rows={categoryRows} label={(row) => t.categories?.[row.category] || row.category} t={t} />
      <Group title={labels.byCrop} rows={cropRows} label={(row) => row.crop_name} t={t} />
      <Group title={labels.monthly} rows={monthlyRows} label={(row) => row.month} t={t} />
    </div>
    <p className="history-empty">{t.records}: {data.total_expense_records} · {t.activitiesHeading}: {data.total_activity_records}</p>
  </section>;
}
