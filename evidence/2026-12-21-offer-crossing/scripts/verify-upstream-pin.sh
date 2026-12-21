#!/usr/bin/env bash
# Fetch postfiatd at the pinned commit and verify HEAD + cited lines.
set -euo pipefail
PIN=0085a1ff885d6a446369cf73a4430f75af22be55
WORK="$(mktemp -d)"
echo "+ git init $WORK && cd $WORK"
git init -q "$WORK" && cd "$WORK"
echo "+ git remote add origin https://github.com/postfiatorg/postfiatd.git"
git remote add origin https://github.com/postfiatorg/postfiatd.git
echo "+ git fetch --depth 1 origin $PIN"
git fetch -q --depth 1 origin "$PIN"
echo "+ git checkout FETCH_HEAD"
git checkout -q FETCH_HEAD
echo "+ git rev-parse HEAD"
HEAD_SHA="$(git rev-parse HEAD)"
echo "$HEAD_SHA"
test "$HEAD_SHA" = "$PIN"
echo "PIN VERIFIED: HEAD == $PIN"
echo "+ grep -n tecUNFUNDED_OFFER src/xrpld/app/tx/detail/CreateOffer.cpp"
grep -n "tecUNFUNDED_OFFER" src/xrpld/app/tx/detail/CreateOffer.cpp
echo "+ grep -n tecINSUF_RESERVE_OFFER src/xrpld/app/tx/detail/CreateOffer.cpp"
grep -n "tecINSUF_RESERVE_OFFER" src/xrpld/app/tx/detail/CreateOffer.cpp
echo "+ grep -n maxTickSize include/xrpl/protocol/Quality.h"
grep -n "maxTickSize" include/xrpl/protocol/Quality.h
echo "+ grep -n limitSelfCrossQuality src/xrpld/app/paths/detail/BookStep.cpp"
grep -n "limitSelfCrossQuality" src/xrpld/app/paths/detail/BookStep.cpp
echo "+ grep -n 'Removing unfunded offer' src/xrpld/app/tx/detail/OfferStream.cpp"
grep -n "Removing unfunded offer" src/xrpld/app/tx/detail/OfferStream.cpp
echo "UPSTREAM PIN CHECK PASS"
