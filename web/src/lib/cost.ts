import type { Action } from './types';

/**
 * Cost per action as (share of the amount lost if the payment is fraud, flat cost if it is legitimate), in rupees.
 * Mirrors COST in the scoring core's policy module. The API does not send it, so it is copied here.
 */
export const COST: Record<Action, [number, number]> = {
  allow: [1.0, 0.0],
  step_up: [0.3, 20.0],
  hold: [0.1, 150.0],
  block: [0.0, 500.0],
};

export interface CostRow { action: Action; ifFraud: number; ifLegit: number; expected: number }

export function costTable(amount: number, fraudP: number): CostRow[] {
  return (Object.keys(COST) as Action[]).map((action) => {
    const [mult, legit] = COST[action];
    const ifFraud = mult * amount;
    return { action, ifFraud, ifLegit: legit, expected: fraudP * ifFraud + (1 - fraudP) * legit };
  });
}
