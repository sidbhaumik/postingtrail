"""Synthetic issuer scenarios. Each evidence row has three independent candidate claims."""
from hashlib import sha256
import json

LABELS=('supported','unsupported','contradicted')
CASES="""Authorization|The issuer approved $85.|Approval was granted for $85.|The purchase settled.|The issuer declined the request.
Authorization|A $92 request received partial approval for $60.|Only $60 was approved.|The merchant collected the remainder in cash.|All $92 was approved.
Authorization|The issuer declined for insufficient funds.|Available funds were insufficient.|The account was frozen.|The issuer approved the payment.
Authorization|The authorization timed out without a response.|No response arrived in time.|A network outage caused the timeout.|A response arrived before timeout.
Authorization|The merchant reversed the entire hold.|The hold was fully reversed.|The customer requested cancellation.|The merchant reversed only half of the hold.
Authorization|The authorization expired on May 8.|Expiry was May 8.|The issuer charged a late fee.|Expiry was May 9.
Clearing|Clearing was $24 above authorization.|Authorization was $24 lower than clearing.|A tip caused the difference.|Authorization exceeded clearing.
Clearing|Two clearing rows share a reference.|The reference occurs twice.|The customer was charged twice.|The references differ.
Clearing|The settlement file has not arrived.|The settlement file is missing.|The merchant committed fraud.|The file arrived.
Clearing|The file has 99 of 100 expected items.|One expected item is missing.|The missing item is a refund.|The file has all expected items.
Clearing|The network rejected the batch for an invalid header.|The header failed validation.|A corrected batch was submitted.|The network accepted the batch.
Clearing|Clearing currency EUR and billing currency USD.|Billing is in US dollars.|An FX fee was waived.|Clearing is in USD.
Posting|A $70 debit posted on Monday.|Monday's debit was $70.|The customer disputed the debit.|The debit was $17.
Posting|The credit is pending and has not posted.|Posting is outstanding.|The credit will post tomorrow.|The credit already posted.
Posting|The ledger debit is $10 below clearing.|Clearing exceeds the debit by $10.|A discount caused the gap.|The debit exceeds clearing.
Posting|A $40 refund posted against a $90 sale.|The posted refund was partial.|The remaining $50 was refunded separately.|The $40 refund covered the entire sale.
Posting|The fee was waived in full.|The entire fee was waived.|A supervisor authorized the waiver.|Half the fee was waived.
Posting|The repair job completed with two errors.|Two errors were reported.|Both errors were corrected.|The repair ran without errors.
Fraud|The device is new to this account.|The device was previously unseen on this account.|The device belongs to a thief.|This account previously used this device.
Fraud|The customer denied the purchase.|The customer says they did not make the purchase.|The merchant colluded with a thief.|The customer confirmed making the purchase.
Fraud|The card was locked after three failed PIN attempts.|Three PIN failures preceded the lock.|The card was stolen.|The lock preceded all three failures.
Fraud|The risk score is 91 on a 100 point scale.|The score is 91.|Fraud is confirmed.|The score is 19.
Fraud|The authentication challenge succeeded.|The challenge passed.|The customer received the goods.|The challenge failed.
Fraud|The merchant country differs from the billing country.|The two countries differ.|The cardholder was abroad.|Both countries match.
Disputes|A dispute opened on June 1.|The opening date was June 1.|The customer won the dispute.|The opening date was June 2.
Disputes|Provisional credit is temporary.|The credit is temporary.|It will become permanent tomorrow.|The credit is already permanent.
Disputes|The merchant submitted a receipt.|A receipt was provided.|The signature is genuine.|The merchant provided no receipt.
Disputes|The response deadline is July 5.|A response is due July 5.|The response was sent on time.|The deadline is July 6.
Disputes|The dispute remains open awaiting evidence.|Evidence is outstanding.|The missing document is a passport.|The dispute is closed.
Disputes|The customer withdrew the claim.|The claim was withdrawn.|The merchant paid compensation.|The customer never withdrew the claim.
Controls|A checker must approve closure.|Checker approval is required to close.|The checker approved closure.|Closure requires no approval.
Controls|Escalate if the variance exceeds $100.|A $101 variance requires escalation.|A supervisor received the escalation.|A $101 variance is exempt from escalation.
Controls|Only supervisors may waive a fee.|A waiver requires supervisor authority.|The supervisor waived this fee.|Any employee may waive the fee.
Controls|Retain evidence for at least 30 days.|Keep evidence for 30 days or longer.|The archive is encrypted.|Deletion after one day is permitted.
Controls|A maker cannot approve their own proposal.|Self approval is forbidden.|Two reviewers signed this proposal.|The maker may self approve.
Controls|Refunds require a verified receipt.|Receipt verification is mandatory for refunds.|A refund was issued.|Receipts are optional for refunds."""

def build():
    rows=[]
    for line in CASES.splitlines():
        area,evidence,*claims=line.split('|')
        for claim,target in zip(claims,LABELS,strict=True):
            rows.append(dict(id=len(rows)+1,area=area,evidence=evidence,claim=claim,target=target))
    return rows

BANK=build()
VERSION=sha256(json.dumps(BANK,sort_keys=True).encode()).hexdigest()[:16]
