// Finans ekranlarında ortak kullanılan küçük bileşenler
import clsx from 'clsx';
import { LABELS, money } from '../utils/format';
import { Badge } from './ui';

const TX_TONE = { INCOME: 'green', EXPENSE: 'red', TRANSFER: 'blue', BUY: 'violet', SELL: 'amber' };

export function TxTypeBadge({ type }) {
  return <Badge tone={TX_TONE[type]}>{LABELS.txType[type] || type}</Badge>;
}

export function TxAmount({ tx, className }) {
  const sign = tx.transaction_type === 'INCOME' || tx.transaction_type === 'SELL' ? '+'
    : tx.transaction_type === 'EXPENSE' || tx.transaction_type === 'BUY' ? '−' : '';
  return (
    <span
      className={clsx(
        'num font-semibold',
        tx.transaction_type === 'INCOME' && 'text-emerald-600',
        tx.transaction_type === 'EXPENSE' && 'text-red-600',
        !['INCOME', 'EXPENSE'].includes(tx.transaction_type) && 'text-slate-700',
        className,
      )}
    >
      {sign}{money(tx.amount, tx.currency)}
    </span>
  );
}

/** İşlemin kısa açıklaması: kategori, hesap veya transfer yönü */
export function txSubtitle(tx) {
  if (tx.transaction_type === 'TRANSFER') {
    const from = tx.account_name || (tx.goal_title ? `Hedef: ${tx.goal_title}` : '-');
    const to = tx.target_account_name || (tx.goal_title ? `Hedef: ${tx.goal_title}` : '-');
    return `${from} → ${to}`;
  }
  if (tx.transaction_type === 'BUY' || tx.transaction_type === 'SELL') {
    return `${tx.symbol}, ${tx.quantity} adet${tx.account_name ? ` (${tx.account_name})` : ''}`;
  }
  return [tx.category_name, tx.account_name].filter(Boolean).join(', ');
}

export const BUDGET_TONE = { NORMAL: 'green', WARNING: 'amber', EXCEEDED: 'red' };
export const GOAL_TONE = { ACTIVE: 'blue', COMPLETED: 'green', OVERDUE: 'red' };
