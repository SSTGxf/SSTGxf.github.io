# Validation Classification

Every evidence record, benchmark record and portfolio claim gets one
derived classification. Presentation code may only display the derived
value. An asserted value is kept for audit and is reported as a
downgrade whenever it sits above the derived value.

## Tiers, weakest to strongest

1. `unverified`. The record fails validation, a summary disagrees with
   its raw samples, or a claim references a record that does not exist.
2. `claimed`. A statement with no captured proof. Manual notes, manual
   sources, fewer than 3 repetitions, or no linked artifact with a hash
   all land here.
3. `synthetic`. Produced by simulation or invented example data. This
   is a ceiling, a synthetic source can never rise above it, no matter
   what hardware it names.
4. `reproduced-local`. A hashed artifact backs the record and, for a
   benchmark, at least 3 repetitions with raw samples are present, but
   physical hardware or a complete environment is not established. A
   private-local artifact also caps publishability here in practice,
   the record stays local.
5. `physical-validated`. Physical source, every named device is
   physical hardware, a hashed artifact is linked, at least 3
   repetitions, and the environment records the operating system and
   driver version.
6. `independently-reproduced`. Physical-validated, plus a verifier who
   is not the author.

## Claims and projects

A claim takes the weakest classification among its linked evidence and
benchmark records. A claim with no links is `claimed`. A project takes
the weakest claim. Publishability follows from that, `private-only`
for private-local visibility, `draft-only` when the weakest claim is
unverified, claimed or synthetic, and `publishable` only when every
claim is reproduced-local or better.

## What this classification is not

It says how a number was produced and backed. It does not say the
number is good, competitive or correct in interpretation. A
physical-validated slow result is still slow, and a synthetic fast
result is still synthetic.

## Phase II publishability propagation

Publishability is a privacy gate, separate from the provenance tier.
A project whose claims rest on a record backed by a private-local
artifact is `private-only`, whatever tier that record reached. An
internal visibility project with reproduced-local or better claims
is `internal-only`, not publishable. Only a public-draft visibility
project whose weakest claim is reproduced-local or better, with no
private-local artifact behind its claims, is `publishable`, and even
then the portfolio data build produces a draft document, publication
is a human decision outside the tool. The profile draft is always
private-local and publishable false, and is withheld from every
public-draft build.
