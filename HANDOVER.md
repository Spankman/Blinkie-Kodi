# Handover log

Newest first. Every AI that changes Blinkie adds an entry here before finishing (see [AGENTS.md](AGENTS.md)).

Copy this for each entry:

```
## DATE: short title (who: ChatGPT or Claude)
- Pull request and version:
- What changed, and why Ferg wanted it:
- Files:
- Tested, and what was not tested:
- Still to do, or watch out for:
```

---

## 1 January 2027: Monty screens now match Monty's slips (Claude)

**Version:** Live TV Setup add-on 0.1.32. The skin version is unchanged. Not published until Ferg says yes.

**What changed**

1. **Place Only value.** Monty saves place value as chance x price, so 1.20 means +20%. Blinkie was showing it as +120%. Fixed.
2. **Arrows.** Place and exotics now get the same ↑ → ↓ as Monty's slip, and exotics show chance and value. The cut-offs are copied from `operations/best_place.py` (`arrow`) and `operations/best_exotics.py` (`exotic_arrow`) in Monty-Racing. If they change there, change them here.
3. **The private system's arrows** are read from its published private slip text. The rule behind them is private: do not work it out or write it in this repo.
4. **Next Race fill-ins.** Ferg asked for these in 0.8.4, so they stay. They now say **NOT A MONTY TIP** and carry no arrow, so nobody bets one thinking it's Monty's.
5. **Published exotics stay put.** On Monty's slip a later run can add an exotic in another race but never changes one already shown (`first_of_day` in Monty-Racing). Blinkie was showing the newest run's numbers. Fixed.
6. **Roughies** show the pair-with horse.
7. **Best Bets and RMA.** Monty's later price checks replace `daily/DATE/latest.json` with one that has no board, so Best Bets stopped opening and RMA could report "not completed". Both now fall back to the board saved with the newest slip run in `slips/DATE.json`.
8. **Silks.** `monty_silks.py` now has the same crosses and checked quarters as Monty-Racing's `operations/silks.py` (PR #950). The wording and drawing rules are a copy of that file, so copy future changes across too.

**Files:** `monty.py`, `monty_silks.py`, `addon.xml` and `test_monty.py` under `extras/setup`, plus `tools/build.py`, `tools/kodi_lab.py` and `.github/workflows/build.yml`.

**Tests changed on purpose:** four checks for the words "Ranked alternative" now look for "NOT A MONTY TIP". Checks that fill-ins had arrows now check that they don't.

**Not tested:** Ferg's actual Android box.

**Watch out for**

- Pull request #46 (ChatGPT, skin 0.8.9) also edits `tools/build.py`, `tools/kodi_lab.py` and `build.yml`, on different lines. Whichever goes second should bring in the other first.
- The rollback copy of setup 0.1.31 is checked by version only. Pin its SHA-256 in `build.yml` like the others if you can download it.

## Before 1 January 2027 (ChatGPT)

Blinkie up to 0.8.8 was built before this log existed. See the closed pull requests, `README.md` and issue #1.
