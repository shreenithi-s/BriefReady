export type ConfirmationState =
  | "unconfirmed"
  | "confirmed"
  | "stale";

export interface ConfirmationRequest {
  revision: string;
  confirmed: true;
}

export interface ConfirmationRecord
  extends ConfirmationRequest {
  confirmed_at: string;
}

export interface ConfirmationStatus {
  project_id: string;
  revision: string;
  eligible_for_final_confirmation: boolean;
  confirmation_state: ConfirmationState;
  confirmation: ConfirmationRecord | null;
  blueprint_unlocked: boolean;
  blocker_reasons: string[];
}
