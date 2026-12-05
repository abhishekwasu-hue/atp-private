# Prompt 6 (full engine) - gap review and build plan

Spec: trade-data handover/amw_ew/AMW_EW_PROMPT6_full_engine.md. Base: v0.10.1 (prompt 4 merged, #52; K-E degree rule #53).

## Gap review against v0.10.1 (independent read of the code)
- In place: N3 (guides only score; prompt 7: a correction may complete in price, in time or both - time evidence is a guide), P1, P4, J1 (S1-S14), K-SPEC K1-K20, prompt 4 K-A..K-E.
- Partial: N1, N5, P2, P3, P5, P6, P7, G2, H1-H4, I1-I3, J2, J3, K1, L1, L2, K-H, K-M.
  Lower subwaves are never passed to `guide_scores` (extension / truncation / third-of-third / gap / depth guides stay
  INSUFFICIENT in practice); `Composer.reading` keeps only the best form per leg.
- Missing: N2 (tolerance band), N4 (weights, why, calibration), G1 / G3 (readings, AMBIGUOUS), H5 (reading matrix),
  R1-R2 (deep / sideways scenarios), S1-S2 (instrument comparison), Q1-Q2 (cross-check loop), K2 (verification table),
  K-F, K-G, K-I, K-J, K-K, K-L, K-N.

## Slices
1. Book rule IDs on every FAIL, EQUAL-AT-LIMIT band (N2, K-K), likelihood weight % / why / calibration (N4, K-N). DONE.
2. Reading matrix: every form x partition x position per span, ends included (H1, H2, H5, R1 character + depth), rule IDs per row; K-F, K-H. DONE.
3. Multiple readings (G1-G3), the cross-check loop (Q1-Q2), origin check (N5); K-I, K-J. DONE (G2 nesting: subdivision evidence as before).
4. Live state (I1-I3), scenarios (R1-R2), plans at two degrees (J2-J3), comparison (S1-S2); K-G, K-L, K-M. DONE.
5. Self-verification table (K1-K2), Marathi tables and chart (L1-L2); reference charts to trade-data. DONE.

## Partial items closed (owner: "Continue next job")
- Lower subwaves into the guides (P2, P3, P6, H4 depth), channel break as completion evidence (P5), extension post-mortem
  on the extended wave's own subwaves (P7), nesting into the next larger reading (G2).
