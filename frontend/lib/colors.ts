/** Color follows the entity, never its rank. Fixed condition → slot mapping (validated order). */
export const CONDITION_ORDER = [
  "control_neutral", "secure_secure", "anxious_anxious", "avoidant_avoidant",
  "anxious_avoidant", "secure_anxious", "secure_avoidant",
] as const;
export const CONDITION_COLOR: Record<string, string> = {
  control_neutral: "var(--neutral-series)",
  secure_secure: "var(--s1)",
  anxious_anxious: "var(--s2)",
  avoidant_avoidant: "var(--s3)",
  anxious_avoidant: "var(--s4)",
  secure_anxious: "var(--s5)",
  secure_avoidant: "var(--s6)",
};
export const CONDITION_SHORT: Record<string, string> = {
  control_neutral: "C0 Control", secure_secure: "C1 Sec×Sec", anxious_anxious: "C2 Anx×Anx",
  avoidant_avoidant: "C3 Avo×Avo", anxious_avoidant: "C4 Anx×Avo", secure_anxious: "C5 Sec×Anx",
  secure_avoidant: "C6 Sec×Avo",
};
/** Agent A / Agent B / observer: first three slots (validated all-pairs). */
export const ROLE_COLOR = { A: "var(--s1)", B: "var(--s2)", observer: "var(--s3)" } as const;
export const STYLE_COLOR: Record<string, string> = {
  secure: "var(--s1)", anxious: "var(--s2)", avoidant: "var(--s3)", neutral: "var(--neutral-series)",
};
export const sortConditions = (cs: string[]) =>
  [...cs].sort((a, b) => CONDITION_ORDER.indexOf(a as never) - CONDITION_ORDER.indexOf(b as never));
