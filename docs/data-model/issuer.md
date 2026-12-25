# PostingTrail issuer data contract

One fictional issuer, Meridian Bank. Version 1 covers USD purchase presentments against cardholder postings. Amounts are integer cents. A clearing item is the unit of review. Every reference is synthetic. No PAN, bank credentials or real customer information are needed.

## Relationships

```mermaid
erDiagram
  CUSTOMER ||--o{ ACCOUNT : owns
  ACCOUNT ||--o{ CARD : issues
  CARD ||--o{ AUTHORIZATION : initiates
  MERCHANT ||--o{ AUTHORIZATION : accepts
  CARD ||--o{ CLEARING : identifies
  MERCHANT ||--o{ CLEARING : submits
  ACCOUNT ||--o{ POSTING : receives
  CLEARING ||--o{ POSTING : "candidate reference"
  RUN ||--o{ MANIFEST : observes
  RUN ||--o{ RESULT : evaluates
  CLEARING ||--o{ RESULT : evaluated
  POLICY ||--o{ RESULT : guides
```

The candidate relationship is logical. Never require a posting to exist to ingest clearing. A posting's ID is distinct from its purchase reference. A repeated purchase reference can produce two valid source rows and an ambiguous link. Authorizations are evidence only.

## Logical dictionary

| Entity | Grain and key | Required evidence |
|---|---|---|
| Customer | One synthetic customer per customer ID | Display alias |
| Account | One credit account per account ID | Customer ID, account currency |
| Card | One token per card ID | Account ID, display suffix |
| Merchant | One demo merchant per merchant ID | Display name, category |
| Authorization | One decision per authorization ID | Card, merchant, purchase reference, event time, amount |
| Clearing | One presentment per clearing ID | Account, card, merchant, purchase reference, amount, business date, posting batch, cutoff |
| Posting | One entry per posting ID | Account, purchase reference, amount, batch, first visible run |
| Run | One snapshot per run ID | As-of timestamp, seed and generation size |
| Manifest | One expected batch per run and feed | Delivery status, expected rows and amount. Missing totals are unknown |
| Policy | One version per policy ID | Title, body, effective date and demo version |
| Result | One clearing ID per run | Candidate count, reason, policy ID and evidence references |

Use Bronze for immutable demo deliveries, Silver for typed linked entities and Gold for run-specific investigation results. Keep expected labels outside application views. In this fixed fixture a card and merchant retain their original attributes. A production implementation needs effective dates and issuer-specific mappings.

## Replay and acceptance

Use Dec 12, 2026 Chicago local time (UTC−06). P17 is due by 07:30. The remaining posting cohort P18 has an independent delivery control. A single pending purchase has a noon posting cutoff.

| Snapshot | P17 evidence | TXN-104829, $849.99 | Procedure |
|---|---|---|---|
| 08:00 | No manifest received | Data blocked | DATA-204 |
| 10:00 | Verified empty delivery | Missing posting candidate | OPS-203 |
| 11:30 | Corrected delivery with one matching entry | Matched | OPS-101 |

Verify the batch before evaluating the financial difference. Group eligible postings by account, purchase reference and currency before joining clearing. Retain each candidate ID. Check zero candidates against cutoff, multiple candidates before comparing amounts, and singleton pairs in cents. A missing warehouse row alone cannot prove account impact.

| Additional fixture | Expected result | Procedure |
|---|---|---|
| TXN-104830, $129.80 cleared vs $124.80 posted | Amount mismatch | OPS-205 |
| TXN-104831, two $245.00 candidates | Ambiguous link | OPS-206 |
| TXN-104832, $63.00 after cutoff | Missing posting candidate | OPS-203 |
| TXN-104833, $18.75 before cutoff | Pending | OPS-201 |

For 120 purchases the expected exact matches are 115, 115 and 116. P18 has 118 posting rows. Reconcile total clearing cents once per item across all result buckets. The two $245 candidates contribute $245 to review value, never $490. Historical runs must not see later deliveries. No automated financial writes.
