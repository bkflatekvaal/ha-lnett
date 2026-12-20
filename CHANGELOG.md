# Changelog

## v0.2.0

Refresh published prices at midnight in Europe/Oslo instead of every 24 hours
from the previous refresh. Handle daylight saving time, retry failed updates
after 15 minutes, and cancel scheduled and in-flight updates on unload.
Add coordinator regression tests for scheduling, failures, recovery, and cleanup.
Run the test suite automatically against Home Assistant 2025.1 and 2026.12.

## v0.1.9

Select the latest published price list effective on the current date in Europe/Oslo.
Future price lists are ignored until their effective date, and tariff values are
read only from the selected price list to avoid mixing current and future prices.
Add regression tests for the new-year switch, price-list ordering, future-only
lists, and incomplete active lists.

## v0.1.8

Discover capacity tariff tiers dynamically so added, adjusted, or split tiers are
reflected automatically after a tariff refresh.

## v0.1.7

Add local Home Assistant brand images with light and dark theme variants.

## v0.1.6

Fix the parser test module loading and remove a duplicate Home Assistant sensor import.

## v0.1.5

Fix: actually register the `Total` sensor during sensor platform setup.

## v0.1.4

All numeric tariff sensors now use Home Assistant `state_class: measurement`. The `Day tariff` binary sensor intentionally has no state class.

## v0.1.3

Adds `Total`: current energy tariff + consumption tax + Enova fee, with Day total and Night total attributes.

## v0.1.2

`Energy tariff` now exposes `Day` and `Night` price attributes, uses measurement state class, and the dynamic entities use consistent English names: `Energy tariff` and `Day tariff`.

## v0.1.0

Initial integration with current, day, and night/weekend energy tariffs,
electricity consumption tax, Enova fee, capacity tariffs, and a day-tariff
binary sensor. Fetch tariff data every 24 hours and switch between day and
night/weekend tariffs automatically.
