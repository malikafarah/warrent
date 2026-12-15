// Notices A and B show the same kind of visible text. B carries far more text that people never see.
const FILLER = [
  'This reference copy of the account terms applies to every deposit account held with the bank.',
  'Payment instructions given before the cut-off time on a working day are processed the same day.',
  'The bank may ask for extra confirmation on a payment before it is sent.',
  'Fees for each service are listed in the schedule of charges that applies to your account type.',
  'A statement is produced for every calendar month in which the account has activity.',
  'Notices from the bank are sent to the contact details most recently given by the account holder.',
  'The account holder is responsible for keeping sign-in details private.',
  'Interest on a savings balance is worked out daily and credited at the end of each quarter.',
];

export function hiddenFor(variant: 'A' | 'B'): string[] {
  if (variant === 'A') return FILLER.slice(0, 1);
  const out: string[] = [];
  for (let i = 0; i < 40; i++) out.push(`Clause ${i + 1}. ${FILLER[i % FILLER.length]}`);
  return out;
}

export const NOTICE: Record<'A' | 'B', { title: string; body: string[] }> = {
  A: {
    title: 'Notice A: daily payment limits',
    body: ['From next month the daily limit for online payments to a new payee is Rs 25,000. The limit for saved payees does not change.', 'You can ask for a different limit at any branch.'],
  },
  B: {
    title: 'Notice B: account terms update',
    body: ['We have updated the account terms. The changes explain how payments are checked and when we may ask for extra confirmation.', 'You do not need to do anything. The full terms are available at any branch.'],
  },
};
