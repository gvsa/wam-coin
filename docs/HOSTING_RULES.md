# What the hosts forbid, and the rules we keep on top of it

This project has lost accounts to rules nobody here had read. This file
exists so that the next one is not.

**2026-09-24.** A step in `platform-build.yml` mined two regtest blocks on a
GitHub runner. The account was suspended within the hour, and with it went the
repository, every release download, `raw.githubusercontent.com` and
`wamcoin.org` — all 404 to the public, on a release day. The chain was
worthless and the intent was a correctness proof. Neither is visible to an
abuse detector.

**2026-10-29.** The replacement account was suspended. GitHub sent no message
and gave no reason — but the reason was watched happening. A workflow was
started, it failed, and it was started again. Once, twice, three times, with
nothing changed between the runs. That is the fourth item in their Actions
list, word for word: a burden *"disproportionate to the benefits provided to
users"*. Nothing new could come out of a repeated run, and a detector counts
runs and cannot see an intention.

And on **2026-10-31**, before that had been said aloud, the gap was filled
here with a different guess — that building on CI had caused it — a rule was
built on the guess, and the release pipeline was nearly deleted to honour it.

**Both answers were already held by somebody.** The first was in this
repository, in the comment above the step that caused it. The second was in
the founder's memory, and nobody asked him.

So: read what they forbid, ask what was seen, write both down, and stop
inventing.

## What GitHub forbids in Actions

Read from
<https://docs.github.com/en/site-policy/github-terms/github-terms-for-additional-products-and-features>
on 2026-10-31. The first four apply **whether or not the runner is
self-hosted**:

> * Cryptomining
> * Disrupting, gaining, or attempting to gain unauthorized access to, any
>   service, device, data, account, or network
> * The provision of a stand-alone or integrated application or service
>   offering the Actions product or service
> * Any activity that places a burden on our servers, where that burden is
>   disproportionate to the benefits provided to users

And on GitHub-hosted runners only:

> * any other activity unrelated to the production, testing, deployment, or
>   publication of the software project

**Read that last line the other way round and it is a permission.** Production,
testing, deployment and publication of the software project is what hosted
runners are *for*, and it is exactly and only what this project asks of them.
Building a release on CI was never the fault and is not one now. The line is
not between our machines and theirs. It is between work and **proof of work**.

## What GitHub forbids on the account

From <https://docs.github.com/en/site-policy/acceptable-use-policies/github-acceptable-use-policies>,
read the same day. The headings that could plausibly touch a project like this
one, with the operative words:

| Section | The words |
|---|---|
| Spam and Inauthentic Activity | "automated excessive bulk activity and coordinated inauthentic activity"; "rank abuse, such as automated starring or following" |
| Information Usage Restrictions | data from the Service must not be used "for spamming purposes, including for the purposes of sending unsolicited emails to users" |
| Advertising | a repository "should not be advertising or promotional marketing" |
| Excessive Service Use | usage "significantly excessive in relation to other users of similar features" can suspend the account |
| Site Access and Safety | nothing that "uses our servers to disrupt or to attempt to disrupt" |
| Intellectual Property, Authenticity | nothing that "impersonates any person or entity" |

Read again on 2026-12-24, with two more that apply here. The Terms of Service
(section H) allow the API to be cut off for requests that are too frequent, and
(section B.3) allow one free account to a person. And the page on *Active
Malware or Exploits* permits research into vulnerabilities, proofs included,
and recommends that such a repository says plainly what it holds and names a
contact. `wam-lab` is that kind of repository.

**Enforcement:** "GitHub retains full discretion to take action in response to
a violation of these policies, including account suspension." No advance
notice is promised, except before deleting a repository for bandwidth. There
is a **reinstatement and appeal** process, and it is the only way to be told a
reason.

## The rules, then

1. **No proof of work on anybody's hosted runner.** `wam-miner --check` builds
   a block and hashes nothing, and that is what CI gets. `--solo` mines, and
   runs only on hardware this project controls, through
   `scripts/test/test_platform_solo.sh`. *Enforced by `scripts/check_ci_mining.py`,
   in the sweep, over every vendor's CI definition and not only GitHub's.*
2. **CI does only what builds, tests, packages or publishes this project.** No
   errand that would run just as well on a laptop, no job kept alive to hold a
   machine, nothing unrelated to the software in this repository. A node or a
   wallet is started there only to test the file that was just built: on an
   empty private chain, with its network switched off by `-networkactive=0`.
   *Enforced by `scripts/test/test_ci_never_reaches_the_network.py`, in the
   sweep and in the pre-push hook.*
3. **Nothing automated is ever pointed at anyone else's account or
   repository.** Every listing request this project has opened was opened by
   hand, one venue at a time, and that is not a style — it is this rule. No
   scripted stars, follows, issues or comments, anywhere, for any reason.
4. **No bulk mail, and no contact list built from the platform.** Anybody who
   writes to us is answered; nobody is written to because their address was
   scraped.
5. **One identity.** A second account is never created to get around a limit,
   a suspension, or a rate. When an account is lost, the work moves to a named
   successor and the signed channel list says so.
6. **The heavy or the long job runs on our machines.** Not because the hosts
   forbid it, but because a burden "disproportionate to the benefits provided
   to users" is judged by them and not by us, and that is a judgement not
   worth standing under.
7. **A failing job is read, not repeated.** The log is read, the failure is
   reproduced on a machine of ours — `build_linux.sh`, `build_windows.sh` and
   the test scripts all run without a runner — fixed, and run again once.
   A single retry for a genuine flake is a retry; the third run of one
   workflow against one commit is what was being done when the second account
   went. *Counted by `scripts/check_ci_reruns.py`, in the sweep. It cannot
   stop the click. It reads the count before the next release instead of
   after the next suspension. From 2026-12-24 it also refuses the third run of
   a workflow in one day, whatever the commit: a tag that moves gives every
   run a commit of its own.*
8. **Nothing on GitHub starts by itself.** Every workflow waits for a person on
   the Actions page. A push, a tag and a clock start none of them, and a
   release is built on machines this project owns. *Enforced by
   `scripts/check_ci_starts_by_hand.py`, in the sweep and in the pre-push
   hook, which asks it of the commit that is leaving.*
9. **What is on GitHub is added to, never undone.** A tag is made once, when
   the tree is quiet, and is not moved. No branch, release or draft is deleted
   to be made again. If something there really must be undone, that is the
   owner's decision and not a step in a script. *Enforced for pushes by
   `scripts/check_github_push.py`, in the hook.*
10. **A handful of pushes in a day, and one request where one will do.** Six
    pushes at the most, so commits are batched. No upload and no request to
    GitHub is retried in a loop. *The same script counts the pushes.* The Mac
    build waits for its machine in eight turns, inside one run, because GitHub
    drops a job that was given none after fifteen minutes and its own staff say
    to ask again (<https://github.com/actions/runner-images/issues/15291>). The
    first turn that is given a machine is the last, whatever comes of the
    build. *Held by `scripts/test/test_one_mac_build.py`, in the sweep.* No
    release needs it: since v0.1.18 the Mac files are made on our own machine,
    as [RELEASING](RELEASING.md) says.

## The account itself

Measured 2026-10-31 against `wamcoin-Project`:

| | state | |
|---|---|---|
| organisation 2FA requirement | **off** | should be on |
| owners | **one** | one pair of hands — and no defence at all against the organisation itself being suspended |
| default repository permission | read | correct |
| Actions on our own repository | disabled | a setting, not a guarantee — rule 1 is the guarantee |

Two-factor authentication on the account itself cannot be read with the token
this project uses, which is correct: the token has `repo`, `workflow`,
`read:org` and `gist`, and `gist` is not used by anything here.

**An owner is not a way back, and the first draft of this file implied that
it was.** The failure that has happened twice is not "the person holding the
account was lost". It is the account, and everything under it, being
suspended in one motion. **An organisation with ten owners that is itself
suspended is suspended.** Nothing held inside a host defends against the
host.

What does defend against it is already built, and it has now worked twice:
the repository is published at three companies, and each suspension took one
of the three. GitLab and Gitea were untouched on both days, and the signed
`CHANNELS.txt` sends people to a domain rather than to any account.

So a second owner is worth having for two smaller and truer reasons. One: a
person can be unreachable, ill, or away, and a single pair of hands is a
single point of failure in time rather than in infrastructure. Two, and
larger: a project that says a coin must not sit in few hands cannot answer
for a repository that sits in one.

The founder's decision, 2026-10-31: **a second owner when a developer has
built something and proved himself**, and the wallet now being written is
that proof. Not a title handed out in advance.

## What was decided, and what is not known

**No appeal.** GitHub's reinstatement form exists and the founder's judgement
on 2026-10-31 was that it returns the same letter and reopens nothing. The
answer the appeal would have been asked for is already in this file, from
somebody who saw it. If they reopen an account unasked, that is their
business.

**A way back exists.** There is a second account, held separately. The rule
that matters is 5: a second account is never made to get around a suspension
— it is there so that a lost account does not end the project, and the signed
`CHANNELS.txt` is what says which name is ours.

**Still not known:** nothing that changes a rule here. GitHub never stated a
cause for 2026-10-29, and this file does not pretend their silence is
agreement — it records what was observed, says who observed it, and leaves
the two apart.
