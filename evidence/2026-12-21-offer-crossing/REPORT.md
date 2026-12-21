# Postfiatd offer-crossing and lifecycle economics

Pinned commit: `0085a1ff885d6a446369cf73a4430f75af22be55`
(postfiatorg/postfiatd). Every line citation below was verified with
`grep -n` / direct reads on a local checkout at that pin
(`git rev-parse HEAD` equal to the pin). Labels: **verified** =
citation plus harness case; **modelled** = arithmetic reproduced in
`harness/model.py`; **documented-only** = cited in source, not
modelled; **unproven** = not established by this pack.

Limits, stated plainly: no live node was run, no transaction was
submitted, and live execution is **unproven**. The harness is a
synthetic Python-stdlib model (integer/Fraction arithmetic) over the
cited rules; it does not execute postfiatd code, STAmount
mantissa/exponent encoding, autobridging through XRP, AMM synthetic
offers, transfer-fee composition inside `flow()`, or permissioned
domain books. Those paths are **documented-only** where cited and
otherwise **unproven**. Live reserve values, amendment state, and
book contents on any network are **unproven**.

Terminology as in source: a created offer states `TakerPays` (what a
future taker pays the creator) and `TakerGets` (what the taker gets
from the creator). During crossing the creator is the taker, so the
amounts reverse: `takerAmount(saTakerGets, saTakerPays)`
(`src/xrpld/app/tx/detail/CreateOffer.cpp:693-694`). Below, "in" is
what the crossing creator gives, "out" is what they receive; quality
is the out/in ratio, higher is better for the taker
(`include/xrpl/protocol/Quality.h:104-109`).

## 1. Creation: preflight, preclaim, reserve, owner count

- Flags `tfPassive=0x00010000`, `tfImmediateOrCancel=0x00020000`,
  `tfFillOrKill=0x00040000`, `tfSell=0x00080000`
  (`include/xrpl/protocol/TxFlags.h:98-101`). **verified**
- Preflight (`CreateOffer.cpp:68-146`), exact codes in source order:
  hybrid without domain or ImmediateOrCancel+FillOrKill together is
  `temINVALID_FLAG` (`:76-86`); expiration present and zero is
  `temBAD_EXPIRATION` (`:88-94`); cancel sequence zero is
  `temBAD_SEQUENCE` (`:96-101`); illegal amounts `temBAD_AMOUNT`
  (`:106-107`); native-for-native and non-positive amounts
  `temBAD_OFFER` (`:109-118`); same currency+issuer `temREDUNDANT`
  (`:126-130`); bad currency code `temBAD_CURRENCY` (`:132-136`);
  native/issuer mismatch `temBAD_ISSUER` (`:138-143`).
  **verified / modelled** (`preflight_*`, 12 cases).
- Preclaim (`CreateOffer.cpp:148-230`): missing creator account
  `terNO_ACCOUNT` (`:163-165`); either issuer globally frozen
  `tecFROZEN` (`:171-176`); creator funds for TakerGets at or below
  zero `tecUNFUNDED_OFFER` — an offer must be at least partially
  funded (`:178-184`); cancel sequence not strictly in the past
  `temBAD_SEQUENCE` (`:188-193`); already expired `tecEXPIRED` when
  `featureDepositPreauth` is enabled, else `tesSUCCESS` (`:195-206`);
  domain specified but creator not in it `tecNO_PERMISSION`
  (`:223-228`). The accept-asset check for non-native TakerPays
  (`:208-219`) is **documented-only**. The rest is
  **verified / modelled** (`preclaim_*`).
- Reserve is charged only for placing the uncrossed remainder, not
  for crossing: placement requires prior balance at least
  `accountReserve(ownerCount + 1)`, else `tecINSUF_RESERVE_OFFER` —
  but if anything crossed, the reserve failure is forgiven and the
  remainder is simply not placed (`CreateOffer.cpp:818-843`).
  `accountReserve(ownerCount) = reserve + ownerCount * increment`
  (`include/xrpl/protocol/Fees.h:43-52`); compiled defaults modelled
  here are reserve base 10 XRP and increment 2 XRP
  (`src/xrpld/core/Config.h:72`, `:75`). Placement increments owner
  count by exactly 1 (`CreateOffer.cpp:859`); the placed entry
  records account, sequence, book directory, both amounts, owner/book
  nodes, and expiration/passive/sell/domain when present
  (`CreateOffer.cpp:905-921`, **documented-only** for field layout).
  **verified / modelled** (`place_reserve_*`,
  `place_crossed_reserve_forgiven_no_place`, `reserve_owner5`).
- A fully crossed offer places nothing and changes no owner count:
  either remaining side zero returns success before placement
  (`CreateOffer.cpp:763-767`). **verified / modelled**
  (`place_fully_crossed_no_owner_count`).

## 2. Crossing and taker logic

- `flowCross` re-checks funding after fees: taker in-balance at or
  below zero returns `tecUNFUNDED_OFFER` even though preclaim passed
  (`CreateOffer.cpp:329-342`). **verified / modelled**
  (`cross_taker_unfunded`).
- Gateway transfer rate: for a non-native in-asset not issued by the
  creator, `sendMax` is the in-amount multiplied by the transfer rate
  rounding up, then capped at the actual balance; the quality
  threshold is `Quality{takerAmount.out, sendMax}`
  (`CreateOffer.cpp:344-374`). **verified / modelled** (`sendmax_*`);
  transfer-fee composition inside `flow()` is **documented-only**.
- Threshold and passive: the threshold is the offer's own quality;
  `tfPassive` increments it, so a passive offer crosses only offers
  of strictly better quality (`CreateOffer.cpp:362-370`). The book
  step crosses resting offers with quality at least the threshold on
  the default path (`src/xrpld/app/paths/detail/BookStep.cpp:464-467`).
  Equal quality therefore fills a normal offer and does not fill a
  passive one. **verified / modelled**
  (`cross_passive_equal_quality_no_fill`,
  `cross_passive_better_quality_fills`, `cross_worse_quality_no_fill`).
- `tfSell` fixes the in side and accepts more out than stated:
  delivery is uncapped (native) or half the maximum value (issued,
  to leave room for a transfer rate), and crossing runs in sell mode
  (`CreateOffer.cpp:387-404`); otherwise delivery is exactly the
  stated out amount. Partial payment is allowed except under
  FillOrKill (`CreateOffer.cpp:407-422`). Autobridging through XRP
  when neither side is native (`:376-386`) is **documented-only**.
  **verified / modelled** (`cross_sell_accepts_more_out`,
  `cross_better_quality_capped_by_want`).
- Stale offers found during crossing are deleted from both the flow
  sandbox and the cancel sandbox (`CreateOffer.cpp:424-431`), so
  their removal survives even a FillOrKill abort (see section 5).
  **documented-only** (sandbox plumbing), removal conditions
  **verified** in section 5.
- Crossing exceptions return `tecINTERNAL` with the offer unchanged
  (`CreateOffer.cpp:517-522`); `tecFAILED_PROCESSING` on an open
  ledger is downgraded to `telFAILED_PROCESSING`
  (`CreateOffer.cpp:734-735`). **documented-only**.

## 3. Quality and tick-size rounding

- Quality is stored as a custom floating-point inverse ratio; higher
  quality has a lower internal integer (`Quality.h:104-119`).
  `QUALITY_ONE = 1'000'000'000` (`Quality.h:102`); tick size bounds
  are `minTickSize = 3`, `maxTickSize = 16` (`Quality.h:116-117`).
  **verified**
- Effective tick size is the minimum of the two issuers' `sfTickSize`
  values (native sides skipped), starting from `maxTickSize`
  (`CreateOffer.cpp:653-666`). Only if it is below `maxTickSize` is
  the offer rounded: quality is rounded up to that many digits
  (`Quality::round`, `src/libxrpl/protocol/Quality.cpp:183-212` —
  mantissa plus modulus-minus-one, then truncated), and the inexact
  side is recomputed at the rounded rate, explicitly "as if the
  offer happened to execute at a slightly better (for the placer)
  rate": sell rounds TakerPays, buy rounds TakerGets
  (`CreateOffer.cpp:666-691`). If either side rounds to zero, nothing
  is placed and the (success) result stands (`:686-690`). The book
  rate is then recomputed from the rounded amounts (`:691`).
  **verified** for selection/direction/zero rule; the harness
  tick arithmetic is a decimal significant-digit **modelled**
  analogue (`tick_*`) — exact STAmount mantissa encoding is
  **documented-only**, not modelled.
- Placed rate is the original (post-tick) rate, not a rate implied by
  the crossed remainder: "the rate at which it will be placed, even
  if crossing offers change the amounts" (`CreateOffer.cpp:603-607`,
  book insertion at `:865-878`). **verified** (citation),
  **documented-only** (directory mechanics).

## 4. Partial fills and the remaining offer

- After crossing, the remainder preserves the original quality, with
  asymmetric rounding. Buy (not sell): remaining out is stated out
  minus actual out received, floored at zero; remaining in is
  `mulRound(remaining out, rate, round up)`
  (`CreateOffer.cpp:498-510`). Sell: remaining in is stated in minus
  actual in spent (gateway-rate portion divided back out), floored at
  zero; remaining out is `divRoundStrict(remaining in, rate, round
  down)` under `fixReducedOffersV1`, rounding up without it — the
  amendment exists because rounding up could place a reduced offer
  that blocks the book (`CreateOffer.cpp:453-497`). If crossing
  exhausted the creator's funds, both remaining sides are cleared and
  no offer is placed (`:440-446`). **verified / modelled**
  (`cross_partial_*`, `after_cross_*`).
- A partially funded resting offer is not removed; its effective
  amounts are capped by owner funds via `ceil_out` (strict,
  round-down variant under `fixReducedOffersV1`), and an effective
  side at or below zero under that amendment makes it removable
  (`src/xrpld/app/tx/detail/OfferStream.cpp:189-228`).
  **verified** for the cap rule; harness models the cap directly
  (`resting_partially_funded_capped`), ceil encoding
  **documented-only**.
- FillOrKill: any remainder kills the whole operation, nothing is
  placed, only fees (and stale-offer removals, section 2) stand;
  result `tecKILLED` under `fix1578`, else `tesSUCCESS`
  (`CreateOffer.cpp:793-800`; sandbox choice at `:941-961`).
  ImmediateOrCancel: remainder is cancelled, not placed,
  `tesSUCCESS` — except zero crossing under
  `featureImmediateOfferKilled` returns `tecKILLED`
  (`CreateOffer.cpp:804-814`). **verified / modelled** (`place_fok_*`,
  `place_ioc_*`).

## 5. Expiry, cancel, self-crossing, unfunded removal

- Expiry test is `parentCloseTime >= expiration`
  (`src/libxrpl/ledger/View.cpp:175-182`); boundary equality is
  expired. An already-expired creation short-circuits in apply as in
  preclaim: `tecEXPIRED` with `featureDepositPreauth`, else
  `tesSUCCESS`, placing nothing (`CreateOffer.cpp:629-642`).
  **verified / modelled** (`expiry_*`, `preclaim_expired_*`).
- Resting-offer cleanup is lazy, at the book tip during a later
  crossing/payment stream, in this order: missing entry, expired
  (`expiration <= stream expiry`), zero amount, deep-frozen, no
  longer in domain, then unfunded (`OfferStream.cpp:231-412`).
  Expired, zero, deep-frozen, and out-of-domain offers are
  permanently removed (`permRmOffer`, `:256-303`). An offer whose
  owner funds are at or below zero is permanently removed only if it
  was *found* unfunded (pristine-view funds equal current funds);
  one that *became* unfunded during this crossing is skipped and
  logged but not permanently removed (`:314-340`). The same
  found/became distinction applies to tiny reduced-quality offers
  (`:374-397`, **documented-only**). Permanent removal in the flow
  stream is deferred through `removableOffers` to `offerDelete`
  (`OfferStream.cpp:415-425`; `CreateOffer.cpp:424-431`).
  **verified / modelled** (`resting_expired_*`, `resting_found_*`,
  `resting_became_*`, `resting_deep_frozen_*`).
- `offerDelete` removes owner-directory and book-directory entries
  (plus additional books for hybrid domain offers), decrements owner
  count by 1, and erases the entry; a null entry is `tesSUCCESS`
  (`View.cpp:1926-1980`). **verified / modelled** via cancel cases.
- Cancel (`src/xrpld/app/tx/detail/CancelOffer.cpp:28-81`): sequence
  zero `temBAD_SEQUENCE` (`:31-35`); missing account `terNO_ACCOUNT`
  (`:48-50`); offer sequence not strictly past `temBAD_SEQUENCE`
  (`:52-57`); present offer is deleted (owner count released);
  missing offer is still `tesSUCCESS` (`:73-80`). Creation can also
  carry a cancel sequence: missing is not an error, present is
  deleted before crossing (`CreateOffer.cpp:613-627`,
  **documented-only**). **verified / modelled** (`cancel_*`,
  `lifecycle_place_then_cancel`).
- Self-crossing: on the default path, when the tip resting offer is
  the creator's own and its quality is at least the threshold, the
  old offer is deleted and crossing continues — it is neither filled
  against itself nor skipped in place, because a skipped tip offer
  would block the book (`BookStep.cpp:406-455`). Below-threshold own
  offers and autobridged (non-default-path) own offers are not
  deleted by this rule. A payment never limits self-cross quality
  (`BookStep.cpp:281-293`, **documented-only**).
  **verified / modelled** (`self_cross_*`).

## 6. Findings

- F1. Reserve/owner-count cost attaches only to the placed
  remainder. Fully crossed, ImmediateOrCancel, and FillOrKill offers
  place nothing and add no owner count; a crossed-but-unplaced
  remainder even forgives an insufficient reserve, while an uncrossed
  offer one drop short fails `tecINSUF_RESERVE_OFFER`
  (`CreateOffer.cpp:763-843`). **verified / modelled**
- F2. The crossing threshold is the offer's own quality, passive
  raises it by one quality step (strictly-better only), and
  self-crossing deletes the creator's own tip offer instead of
  filling or skipping it (`CreateOffer.cpp:362-370`;
  `BookStep.cpp:442-467`). **verified / modelled**
- F3. Remainder rounding is direction-asymmetric and
  amendment-gated: buy rounds remaining-in up, sell rounds
  remaining-out down only under `fixReducedOffersV1`; tick-size
  rounding takes the minimum issuer tick size and moves the inexact
  side in the placer's favour, with round-to-zero silently placing
  nothing (`CreateOffer.cpp:453-510`, `:653-691`).
  **verified / modelled** (tick encoding documented-only)
- F4. Lifecycle cleanup is lazy and conditional: expired/unfunded
  resting offers persist until encountered at a book tip; found-
  unfunded is permanently removed but became-unfunded is not;
  cancelling a missing offer succeeds; expired creation is
  `tecEXPIRED` only under `featureDepositPreauth`
  (`OfferStream.cpp:256-340`; `CancelOffer.cpp:73-80`;
  `CreateOffer.cpp:195-206`). **verified / modelled**
- F5. Exact error taxonomy is stage-specific: `tem*` malformed in
  preflight (flags, expiration, amounts, redundancy, currency,
  issuer), `terNO_ACCOUNT` / `tecFROZEN` / `tecUNFUNDED_OFFER` /
  `tecEXPIRED` / `tecNO_PERMISSION` in preclaim, `tecUNFUNDED_OFFER`
  again in `flowCross` after fees, `tecKILLED` for FillOrKill /
  zero-cross ImmediateOrCancel only under their amendments, and
  `tecINSUF_RESERVE_OFFER` only for an uncrossed placement
  (`CreateOffer.cpp:76-230`, `:338-341`, `:793-843`; code values
  `tecUNFUNDED_OFFER = 103`, `tecINSUF_RESERVE_OFFER = 123`,
  `tecEXPIRED = 148`, `tecKILLED = 150` in
  `include/xrpl/protocol/TER.h:284`, `:289`, `:314`, `:316`).
  **verified / modelled**

## 7. Negative cases (harness)

Both IoC+FoK, hybrid without domain, zero expiration, zero cancel
sequence, illegal/native-for-native/zero/negative amounts, same-issue
redundancy, bad currency/issuer, missing account, frozen issuer,
unfunded creator (preclaim and flowCross), cancel sequence not in the
past, expired creation with amendment on/off, domain without
permission, worse-quality and passive-equal-quality non-fills,
self-cross below threshold, became-unfunded non-removal, reserve one
drop short, FillOrKill/ImmediateOrCancel kills with amendments
on/off, cancel missing/zero/not-past/no-account. See
`logs/harness.json` case list (74 cases).

## 8. Unproven

Live-network reserve values and amendment state
(`featureDepositPreauth`, `fix1578`, `featureImmediateOfferKilled`,
`fixReducedOffersV1`, permissioned-domain and hybrid offers),
autobridging and AMM interaction inside `flow()`, exact STAmount /
quality mantissa rounding at encoding level, transfer-fee
composition, directory-full paths (`tecDIR_FULL`,
`CreateOffer.cpp:854`, `:901`, documented-only), invariant-checker
behaviour, and end-to-end execution on a running node. No live node,
no submitted transaction.
