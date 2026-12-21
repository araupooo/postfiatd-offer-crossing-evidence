# Index — 2026-12-21 offer-crossing

Pinned postfiatd `0085a1ff885d6a446369cf73a4430f75af22be55`.
Every claim in REPORT.md maps to a pinned citation or a harness case
(`harness/model.py`, output in `logs/harness.json` / `logs/harness.log`).
CreateOffer.cpp = `src/xrpld/app/tx/detail/CreateOffer.cpp`;
OfferStream.cpp = `src/xrpld/app/tx/detail/OfferStream.cpp`;
BookStep.cpp = `src/xrpld/app/paths/detail/BookStep.cpp`;
View.cpp = `src/libxrpl/ledger/View.cpp`.

| Claim | Source / case | Label |
|---|---|---|
| offer flags passive/IoC/FoK/sell | include/xrpl/protocol/TxFlags.h:98-101 | verified |
| preflight exact tem codes (F5) | CreateOffer.cpp:68-146; preflight_* | verified |
| preclaim ter/tec codes (F5) | CreateOffer.cpp:148-230; preclaim_* | verified |
| accept-asset check | CreateOffer.cpp:208-219 | documented-only |
| reserve only on placed remainder, crossed exception (F1) | CreateOffer.cpp:818-843; Fees.h:43-52; Config.h:72,75; place_reserve_* | verified |
| placement owner count +1, entry fields | CreateOffer.cpp:859,905-921 | verified |
| fully crossed places nothing (F1) | CreateOffer.cpp:763-767; place_fully_crossed_* | verified |
| flowCross unfunded re-check after fees | CreateOffer.cpp:329-342; cross_taker_unfunded | verified |
| gateway sendMax round-up + cap, threshold | CreateOffer.cpp:344-374; sendmax_* | verified |
| passive strictly-better threshold (F2) | CreateOffer.cpp:362-370; BookStep.cpp:464-467; cross_passive_* | verified |
| tfSell accepts more out, partial except FoK | CreateOffer.cpp:387-422; cross_sell_* | verified |
| autobridging via XRP | CreateOffer.cpp:376-386 | documented-only |
| stale-offer deletion both sandboxes | CreateOffer.cpp:424-431 | documented-only |
| crossing exception / failed-processing codes | CreateOffer.cpp:517-522,734-735 | documented-only |
| quality inverse ratio, QUALITY_ONE, tick bounds | include/xrpl/protocol/Quality.h:102,104-119 | verified |
| tick min-of-issuers, placer-favour rounding, zero rule (F3) | CreateOffer.cpp:653-691; Quality.cpp:183-212; tick_* | verified |
| exact STAmount mantissa encoding | Quality.cpp:183-212 | documented-only |
| placed rate is original rate | CreateOffer.cpp:603-607,865-878 | verified |
| partial-fill remainder, asymmetric rounding (F3) | CreateOffer.cpp:434-515; cross_partial_*, after_cross_* | verified |
| partially funded resting cap | OfferStream.cpp:189-228; resting_partially_funded_capped | verified |
| FillOrKill / ImmediateOrCancel kills (F5) | CreateOffer.cpp:793-814,941-961; place_fok_*, place_ioc_* | verified |
| expiry boundary parentClose >= expiration (F4) | View.cpp:175-182; expiry_* | verified |
| expired creation amendment-gated code (F4) | CreateOffer.cpp:195-206,629-642; preclaim_expired_* | verified |
| lazy tip removal order, found vs became unfunded (F4) | OfferStream.cpp:231-412; resting_* | verified |
| tiny reduced-quality removal distinction | OfferStream.cpp:374-397 | documented-only |
| offerDelete dirs, owner count -1, null success | View.cpp:1926-1980; cancel_* | verified |
| cancel exact codes, missing still success (F4) | CancelOffer.cpp:28-81; cancel_* | verified |
| create-with-cancel-sequence | CreateOffer.cpp:613-627 | documented-only |
| self-cross deletes own tip offer (F2) | BookStep.cpp:406-455; self_cross_* | verified |
| payment self-cross never limited | BookStep.cpp:281-293 | documented-only |
| error code values 103/123/148/150 (F5) | include/xrpl/protocol/TER.h:284,289,314,316 | verified |
| directory-full paths | CreateOffer.cpp:854,901 | documented-only |
| constants canonical digest | constants_canonical_sha256_full (full SHA-256 in logs/harness.json) | verified |
| upstream pin fetch + rev-parse | scripts/verify-upstream-pin.sh; CI step 'Verify upstream postfiatd pin (fetch + rev-parse HEAD)'; clean-clone-transcript.txt | verified |
| live values, amendments, autobridge/AMM, execution | — | unproven |

Files: REPORT.md, INDEX.md, harness/model.py,
scripts/verify-upstream-pin.sh, logs/harness.json, logs/harness.log,
clean-clone-transcript.txt, MANIFEST.sha256.
CI: ../../.github/workflows/ci.yml and tamper-abort.yml.
