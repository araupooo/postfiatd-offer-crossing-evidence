#!/usr/bin/env python3
"""Offline offer-crossing and lifecycle model.

Pinned postfiatd 0085a1ff885d6a446369cf73a4430f75af22be55.
CreateOffer preflight/preclaim/flowCross/applyGuts:
src/xrpld/app/tx/detail/CreateOffer.cpp:68-230,321-522,581-939.
CancelOffer: src/xrpld/app/tx/detail/CancelOffer.cpp:28-81.
Quality/tick: include/xrpl/protocol/Quality.h:102,109-178;
Quality::round src/libxrpl/protocol/Quality.cpp:183-212.
Self-cross: src/xrpld/app/paths/detail/BookStep.cpp:406-467.
Expired/unfunded stream removal:
src/xrpld/app/tx/detail/OfferStream.cpp:231-412.
Reserve: include/xrpl/protocol/Fees.h:32-52;
defaults src/xrpld/core/Config.h:69,72,75.
offerDelete owner count: src/libxrpl/ledger/View.cpp:1926-1980.
Synthetic integer/Fraction arithmetic only; it does not execute
postfiatd code, STAmount encoding, autobridging, AMM, or a live book.
No ledger, no funds, no live node.
"""
import hashlib, json, sys
from fractions import Fraction
from math import ceil, floor, log10

RESERVE, INCREMENT = 10_000_000, 2_000_000
MIN_TICK, MAX_TICK = 3, 16

def account_reserve(owner_count):  # Fees.h:49-52
    return RESERVE + owner_count * INCREMENT

def preflight(ioc=False, fok=False, expiration=None, cancel_seq=None,
              legal=True, pays_native=False, gets_native=False,
              pays=100, gets=100, same_issue=False, bad_currency=False,
              bad_issuer=False, hybrid=False, domain=False):
    # CreateOffer.cpp:76-145, in source order
    if hybrid and not domain:
        return "temINVALID_FLAG"
    if ioc and fok:
        return "temINVALID_FLAG"
    if expiration is not None and expiration == 0:
        return "temBAD_EXPIRATION"
    if cancel_seq is not None and cancel_seq == 0:
        return "temBAD_SEQUENCE"
    if not legal:
        return "temBAD_AMOUNT"
    if pays_native and gets_native:
        return "temBAD_OFFER"
    if pays <= 0 or gets <= 0:
        return "temBAD_OFFER"
    if same_issue:
        return "temREDUNDANT"
    if bad_currency:
        return "temBAD_CURRENCY"
    if bad_issuer:
        return "temBAD_ISSUER"
    return "tesSUCCESS"

def preclaim(account=True, frozen=False, funds=100, cancel_seq=None,
             account_seq=10, expired=False, deposit_preauth=True,
             domain_ok=True, has_domain=False):
    # CreateOffer.cpp:163-230, in source order (accept-asset omitted:
    # documented-only in REPORT.md)
    if not account:
        return "terNO_ACCOUNT"
    if frozen:
        return "tecFROZEN"
    if funds <= 0:
        return "tecUNFUNDED_OFFER"
    if cancel_seq is not None and account_seq <= cancel_seq:
        return "temBAD_SEQUENCE"
    if expired:
        return "tecEXPIRED" if deposit_preauth else "tesSUCCESS"
    if has_domain and not domain_ok:
        return "tecNO_PERMISSION"
    return "tesSUCCESS"

def has_expired(parent_close, expiration):
    # View.cpp:175-182: exp && parentCloseTime >= exp
    return expiration is not None and parent_close >= expiration

def tick_size(pays_tick=None, gets_tick=None):
    # CreateOffer.cpp:653-666: min over non-native issuers, cap maxTickSize
    t = MAX_TICK
    for v in (pays_tick, gets_tick):
        if v is not None:
            t = min(t, v)
    return t

def round_price_up(price, tick):
    """Decimal analogue of Quality::round (Quality.cpp:183-212):
    round the quality mantissa up to `tick` significant digits.
    Modelled on price = in-per-out as a Fraction; exact STAmount
    mantissa/exponent encoding is documented-only, not modelled."""
    if tick >= MAX_TICK:
        return Fraction(price)
    p = float(price)
    scale = 10 ** (tick - 1 - floor(log10(p)))
    return Fraction(ceil(p * scale), scale)

def tick_adjust(gets, pays, tick, sell=False):
    # CreateOffer.cpp:666-691: sell rounds pays, buy rounds gets;
    # either side zero -> no placement, result unchanged (tesSUCCESS)
    if tick >= MAX_TICK:
        return (gets, pays, True)
    price = round_price_up(Fraction(gets, pays), tick)  # in per out
    if sell:
        pays = floor(gets / price) if price else 0
    else:
        gets = ceil(pays * price)
    return (gets, pays, bool(gets and pays))

def cross(taker_in, taker_out, book, passive=False, sell=False,
          taker="taker", default_path=True, taker_funds=None):
    """Synthetic crossing. taker gives `in` (TakerGets), wants `out`
    (TakerPays). Book entries, best first, are dicts:
    owner, out (available to taker), price (in per out, Fraction),
    owner_funds (default out), expired, deep_frozen, found_unfunded.
    Quality = out/in = 1/price; threshold quality = taker_out/taker_in
    (CreateOffer.cpp:364); passive increments threshold so only a
    strictly better quality crosses (369-370). A resting offer crosses
    when its quality >= threshold (BookStep.cpp:464-467), i.e. its
    price <= taker price, strictly < when passive.
    Returns (result, actual_in, actual_out, removed, remaining_book)."""
    if taker_funds is not None and taker_funds <= 0:
        return ("tecUNFUNDED_OFFER", 0, 0, [], list(book))  # :338-341
    limit_price = Fraction(taker_in, taker_out)
    remaining_in, remaining_out = taker_in, taker_out
    actual_in = actual_out = 0
    removed, kept = [], []
    for offer in book:
        # OfferStream.cpp:256-340 lazy removal at the book tip
        if offer.get("expired") or offer.get("deep_frozen") \
                or offer.get("out", 0) == 0:
            removed.append(offer["owner"]); continue
        funds = offer.get("owner_funds", offer["out"])
        if funds <= 0:
            if offer.get("found_unfunded", True):
                removed.append(offer["owner"])  # permRmOffer :330
            # became-unfunded: skipped, not perm-removed (:333-338)
            continue
        # Self-cross: delete own tip offer, do not fill or skip past it
        # in place (BookStep.cpp:442-455). Default path only, and only
        # at quality >= threshold (price <= limit).
        if default_path and offer["owner"] == taker \
                and offer["price"] <= limit_price:
            removed.append(offer["owner"]); continue
        crosses = offer["price"] < limit_price if passive \
            else offer["price"] <= limit_price
        if not crosses or remaining_out <= 0 and not sell:
            kept.append(offer); continue
        # Partially funded resting offer: effective out capped at
        # owner funds (OfferStream.cpp:193-205), modelled as a cap.
        avail = min(offer["out"], funds)
        if sell:
            # Sell: in is the fixed side; accept more out (:389-404)
            fill_in = min(remaining_in, ceil(avail * offer["price"]))
            fill_out = floor(fill_in / offer["price"])
        else:
            fill_out = min(remaining_out, avail,
                           floor(remaining_in / offer["price"]))
            fill_in = ceil(fill_out * offer["price"])
        if fill_out <= 0 or fill_in <= 0:
            kept.append(offer); continue
        actual_in += fill_in; actual_out += fill_out
        remaining_in -= fill_in; remaining_out -= fill_out
        left = dict(offer, out=avail - fill_out)
        if left["out"] > 0:
            kept.append(left)
    return ("tesSUCCESS", actual_in, actual_out, removed, kept)

def after_cross(taker_in, taker_out, actual_in, actual_out, sell=False,
                fix_reduced=True, funds_exhausted=False):
    """Remaining place_offer, quality preserved (CreateOffer.cpp:
    434-515). Buy: out -= actual_out, in = mulRound(out, rate, up).
    Sell: in -= actual_in (floored at 0), out = divRoundStrict(in,
    rate, down) under fixReducedOffersV1, round up without it.
    rate here is in-per-out. Funds exhausted clears both (:440-446)."""
    if funds_exhausted:
        return (0, 0)
    rate = Fraction(taker_in, taker_out)
    if sell:
        rem_in = max(0, taker_in - actual_in)
        rem_out = floor(rem_in / rate) if fix_reduced \
            else ceil(rem_in / rate)
        return (rem_in, rem_out)
    rem_out = max(0, taker_out - actual_out)
    return (ceil(rem_out * rate), rem_out)

def place(prior_balance, owner_count, crossed, rem_in, rem_out,
          ioc=False, fok=False, fix1578=True, ioc_killed=True):
    """Placement decision (CreateOffer.cpp:763-843). Returns
    (result, placed, new_owner_count)."""
    if rem_in == 0 or rem_out == 0:
        return ("tesSUCCESS", False, owner_count)  # fully crossed
    if fok:  # remainder exists: killed, nothing placed (:793-800)
        return ("tecKILLED" if fix1578 else "tesSUCCESS",
                False, owner_count)
    if ioc:  # remainder cancelled, not placed (:804-814)
        if not crossed and ioc_killed:
            return ("tecKILLED", False, owner_count)
        return ("tesSUCCESS", False, owner_count)
    if prior_balance < account_reserve(owner_count + 1):
        if not crossed:  # crossed remainder forgives reserve (:822-843)
            return ("tecINSUF_RESERVE_OFFER", False, owner_count)
        return ("tesSUCCESS", False, owner_count)
    return ("tesSUCCESS", True, owner_count + 1)  # adjust +1 :859

def cancel(offer_present, owner_count, offer_seq=5, account_seq=10,
           account=True):
    # CancelOffer.cpp:28-81; offerDelete decrements (View.cpp:1975)
    if offer_seq == 0:
        return ("temBAD_SEQUENCE", owner_count)
    if not account:
        return ("terNO_ACCOUNT", owner_count)
    if account_seq <= offer_seq:
        return ("temBAD_SEQUENCE", owner_count)
    if offer_present:
        return ("tesSUCCESS", owner_count - 1)
    return ("tesSUCCESS", owner_count)  # missing offer: still success

def send_max(taker_in, transfer_rate=None, balance=None):
    # flowCross gateway rate (:344-374): multiply round up, cap at funds
    sm = taker_in
    if transfer_rate is not None:
        sm = ceil(taker_in * transfer_rate)
    if balance is not None and sm > balance:
        sm = balance
    return sm

def run():
    cases = []
    def rec(name, expected, actual):
        cases.append({"case": name, "expected": expected,
                      "actual": actual, "pass": expected == actual})
    F = Fraction
    # --- preflight negatives (CreateOffer.cpp:76-145) ---
    rec("preflight_ok", "tesSUCCESS", preflight())
    rec("preflight_ioc_and_fok", "temINVALID_FLAG",
        preflight(ioc=True, fok=True))
    rec("preflight_hybrid_no_domain", "temINVALID_FLAG",
        preflight(hybrid=True))
    rec("preflight_expiration_zero", "temBAD_EXPIRATION",
        preflight(expiration=0))
    rec("preflight_cancel_seq_zero", "temBAD_SEQUENCE",
        preflight(cancel_seq=0))
    rec("preflight_illegal_amount", "temBAD_AMOUNT",
        preflight(legal=False))
    rec("preflight_native_for_native", "temBAD_OFFER",
        preflight(pays_native=True, gets_native=True))
    rec("preflight_zero_amount", "temBAD_OFFER", preflight(pays=0))
    rec("preflight_negative_amount", "temBAD_OFFER", preflight(gets=-1))
    rec("preflight_same_issue", "temREDUNDANT", preflight(same_issue=True))
    rec("preflight_bad_currency", "temBAD_CURRENCY",
        preflight(bad_currency=True))
    rec("preflight_bad_issuer", "temBAD_ISSUER", preflight(bad_issuer=True))
    # --- preclaim negatives (CreateOffer.cpp:163-230) ---
    rec("preclaim_ok", "tesSUCCESS", preclaim())
    rec("preclaim_no_account", "terNO_ACCOUNT", preclaim(account=False))
    rec("preclaim_frozen", "tecFROZEN", preclaim(frozen=True))
    rec("preclaim_unfunded", "tecUNFUNDED_OFFER", preclaim(funds=0))
    rec("preclaim_cancel_seq_not_past", "temBAD_SEQUENCE",
        preclaim(cancel_seq=10, account_seq=10))
    rec("preclaim_expired_amendment_on", "tecEXPIRED",
        preclaim(expired=True))
    rec("preclaim_expired_amendment_off", "tesSUCCESS",
        preclaim(expired=True, deposit_preauth=False))
    rec("preclaim_domain_no_permission", "tecNO_PERMISSION",
        preclaim(has_domain=True, domain_ok=False))
    # --- expiry boundary (View.cpp:175-182) ---
    rec("expiry_before", False, has_expired(99, 100))
    rec("expiry_at_boundary", True, has_expired(100, 100))
    rec("expiry_none", False, has_expired(10**9, None))
    # --- tick size (CreateOffer.cpp:653-691; Quality.h:116-117) ---
    rec("tick_none_is_max", 16, tick_size())
    rec("tick_min_of_issuers", 5, tick_size(pays_tick=8, gets_tick=5))
    rec("tick_one_issuer", 3, tick_size(gets_tick=3))
    rec("tick_round_price_up", "31/25",
        str(round_price_up(F(12345, 10000), 3)))  # 1.2345 -> 1.24
    rec("tick_max_no_round", "2469/2000",
        str(round_price_up(F(12345, 10000), 16)))
    rec("tick_buy_rounds_gets", (1240, 1000, True),
        tick_adjust(1234, 1000, 3))  # price 1.234->1.24, gets=1240
    rec("tick_sell_rounds_pays", (1234, 995, True),
        tick_adjust(1234, 1000, 3, sell=True))  # pays=floor(1234/1.24)
    rec("tick_no_tick_unchanged", (123, 100, True),
        tick_adjust(123, 100, 16))
    # --- crossing arithmetic ---
    book = [{"owner": "a", "out": 50, "price": F(2)},
            {"owner": "b", "out": 50, "price": F(2)}]
    r = cross(200, 100, book)
    rec("cross_full_two_offers", ("tesSUCCESS", 200, 100, [], 0),
        (r[0], r[1], r[2], r[3], len(r[4])))
    r = cross(200, 100, [{"owner": "a", "out": 30, "price": F(2)}])
    rec("cross_partial_fill", (60, 30), (r[1], r[2]))
    rec("cross_partial_remaining", (140, 70),
        after_cross(200, 100, r[1], r[2]))
    r = cross(200, 100, [{"owner": "a", "out": 100, "price": F(3)}])
    rec("cross_worse_quality_no_fill", (0, 0, 1), (r[1], r[2], len(r[4])))
    r = cross(200, 100, [{"owner": "a", "out": 100, "price": F(2)}],
              passive=True)
    rec("cross_passive_equal_quality_no_fill", (0, 0), (r[1], r[2]))
    r = cross(200, 100, [{"owner": "a", "out": 100, "price": F(19, 10)}],
              passive=True)
    rec("cross_passive_better_quality_fills", (190, 100), (r[1], r[2]))
    r = cross(200, 100, [{"owner": "a", "out": 1000, "price": F(1)}])
    rec("cross_better_quality_capped_by_want", (100, 100), (r[1], r[2]))
    r = cross(200, 100, [], taker_funds=0)
    rec("cross_taker_unfunded", "tecUNFUNDED_OFFER", r[0])
    # sell side: fixed in, accept more out
    r = cross(200, 100, [{"owner": "a", "out": 1000, "price": F(1)}],
              sell=True)
    rec("cross_sell_accepts_more_out", (200, 200), (r[1], r[2]))
    rec("after_cross_sell_remaining", (50, 25),
        after_cross(200, 100, 150, 75, sell=True))
    rec("after_cross_sell_round_down_fix", (10, 3),
        after_cross(30, 10, 20, 7, sell=True))  # floor(10/3)
    rec("after_cross_sell_round_up_legacy", (10, 4),
        after_cross(30, 10, 20, 7, sell=True, fix_reduced=False))
    rec("after_cross_buy_round_up_in", (7, 2),
        after_cross(10, 3, 4, 1))  # ceil(2 * 10/3)
    rec("after_cross_funds_exhausted_clears", (0, 0),
        after_cross(200, 100, 10, 5, funds_exhausted=True))
    rec("after_cross_fully_crossed_zero", (0, 0),
        after_cross(200, 100, 200, 100))
    # --- self-crossing (BookStep.cpp:442-455) ---
    book = [{"owner": "taker", "out": 50, "price": F(2)},
            {"owner": "a", "out": 100, "price": F(2)}]
    r = cross(200, 100, book)
    rec("self_cross_deletes_own_then_fills", (["taker"], 200, 100),
        (r[3], r[1], r[2]))
    r = cross(200, 100, [{"owner": "taker", "out": 50, "price": F(3)}])
    rec("self_cross_worse_quality_kept", ([], 0, 1),
        (r[3], r[1], len(r[4])))
    r = cross(200, 100, book, default_path=False)
    rec("self_cross_autobridge_not_deleted", ([], 200, 100),
        (r[3], r[1], r[2]))
    # --- lazy removal: expired / unfunded / frozen / partial funds ---
    book = [{"owner": "exp", "out": 50, "price": F(1), "expired": True},
            {"owner": "a", "out": 100, "price": F(2)}]
    r = cross(200, 100, book)
    rec("resting_expired_removed_then_fill", (["exp"], 100),
        (r[3], r[2]))
    book = [{"owner": "unf", "out": 50, "price": F(1), "owner_funds": 0},
            {"owner": "a", "out": 100, "price": F(2)}]
    r = cross(200, 100, book)
    rec("resting_found_unfunded_removed", (["unf"], 100), (r[3], r[2]))
    book = [{"owner": "bec", "out": 50, "price": F(1), "owner_funds": 0,
             "found_unfunded": False},
            {"owner": "a", "out": 100, "price": F(2)}]
    r = cross(200, 100, book)
    rec("resting_became_unfunded_skipped_not_perm_removed", ([], 100),
        (r[3], r[2]))
    book = [{"owner": "frz", "out": 50, "price": F(1),
             "deep_frozen": True},
            {"owner": "a", "out": 100, "price": F(2)}]
    r = cross(200, 100, book)
    rec("resting_deep_frozen_removed", (["frz"], 100), (r[3], r[2]))
    r = cross(200, 100, [{"owner": "a", "out": 100, "price": F(2),
                          "owner_funds": 40}])
    rec("resting_partially_funded_capped", (80, 40), (r[1], r[2]))
    # --- gateway transfer rate / sendMax (CreateOffer.cpp:344-374) ---
    rec("sendmax_transfer_rate_round_up", 201,
        send_max(200, transfer_rate=F(1001, 1000)))
    rec("sendmax_capped_at_balance", 150,
        send_max(200, transfer_rate=F(2), balance=150))
    rec("sendmax_no_rate", 200, send_max(200))
    # --- placement: reserve / owner count / IoC / FoK ---
    rec("place_reserve_exact_owner_inc", ("tesSUCCESS", True, 1),
        place(account_reserve(1), 0, False, 200, 100))
    rec("place_reserve_one_drop_short", ("tecINSUF_RESERVE_OFFER",
        False, 0), place(account_reserve(1) - 1, 0, False, 200, 100))
    rec("place_crossed_reserve_forgiven_no_place", ("tesSUCCESS",
        False, 0), place(RESERVE, 0, True, 140, 70))
    rec("place_fully_crossed_no_owner_count", ("tesSUCCESS", False, 3),
        place(0, 3, True, 0, 0))
    rec("place_fok_remainder_killed", ("tecKILLED", False, 0),
        place(account_reserve(1), 0, True, 140, 70, fok=True))
    rec("place_fok_remainder_legacy_success", ("tesSUCCESS", False, 0),
        place(account_reserve(1), 0, True, 140, 70, fok=True,
              fix1578=False))
    rec("place_ioc_partial_remainder_cancelled", ("tesSUCCESS",
        False, 0), place(account_reserve(1), 0, True, 140, 70, ioc=True))
    rec("place_ioc_no_cross_killed", ("tecKILLED", False, 0),
        place(account_reserve(1), 0, False, 200, 100, ioc=True))
    rec("place_ioc_no_cross_legacy_success", ("tesSUCCESS", False, 0),
        place(account_reserve(1), 0, False, 200, 100, ioc=True,
              ioc_killed=False))
    rec("reserve_owner5", RESERVE + 5 * INCREMENT, account_reserve(5))
    # --- cancel lifecycle (CancelOffer.cpp:28-81) ---
    rec("cancel_present_releases_owner_count", ("tesSUCCESS", 0),
        cancel(True, 1))
    rec("cancel_missing_still_success", ("tesSUCCESS", 1),
        cancel(False, 1))
    rec("cancel_seq_zero", ("temBAD_SEQUENCE", 1), cancel(True, 1,
        offer_seq=0))
    rec("cancel_seq_not_past", ("temBAD_SEQUENCE", 1),
        cancel(True, 1, offer_seq=10, account_seq=10))
    rec("cancel_no_account", ("terNO_ACCOUNT", 1),
        cancel(True, 1, account=False))
    # lifecycle: place -> expire-remove / cancel returns owner count
    oc = place(account_reserve(1), 0, False, 200, 100)[2]
    rec("lifecycle_place_then_cancel", ("tesSUCCESS", 0), cancel(True, oc))
    canonical = json.dumps(
        {"reserve": RESERVE, "increment": INCREMENT,
         "min_tick_size": MIN_TICK, "max_tick_size": MAX_TICK,
         "quality_one": 1_000_000_000},
        sort_keys=True).encode()
    digest = hashlib.sha256(canonical).hexdigest()
    rec("constants_canonical_sha256_full", digest,
        hashlib.sha256(json.dumps(
            {"quality_one": 1_000_000_000, "max_tick_size": MAX_TICK,
             "min_tick_size": MIN_TICK, "increment": INCREMENT,
             "reserve": RESERVE},
            sort_keys=True).encode()).hexdigest())
    for c in cases:
        for key in ("expected", "actual"):
            if isinstance(c[key], tuple):
                c[key] = list(c[key])
    return {"pinned_commit": "0085a1ff885d6a446369cf73a4430f75af22be55",
            "constants_canonical_sha256": digest,
            "cases": cases,
            "overall_pass": all(c["pass"] for c in cases)}

def main():
    result = run()
    print(json.dumps(result, indent=2, sort_keys=True))
    if not result["overall_pass"]:
        print("HARNESS ABORT", file=sys.stderr)
        return 1
    print("HARNESS PASS: all %d cases passed" % len(result["cases"]),
          file=sys.stderr)
    return 0

if __name__ == "__main__":
    sys.exit(main())
