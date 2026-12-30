# Maintainer notes (not part of the behaviour description):
# - Drafted from a promise, now bound and gating (spec-kitty/spec-kitty#6260,
#   under BDD epic #6133). Its steps are implemented in
#   acceptance-jvm/steps/{Arrange,Act,Assert}Steps.java; the approved-state
#   arrange reuses the shipped MissionLifecycle builders (#6137). The third
#   scenario is the same-fixture positive control: it proves the builders reach
#   an approved, accepted Mission and that consolidate runs, so the refusal
#   scenario cannot pass because the fixture silently did nothing.
# - The reviewer's rejection is a real `spec-kitty agent status emit` call. That a rejection holds
#   although the approval came from a clock that runs ahead is guarded by
#   tests/consolidation/test_wall_clock_claim_p0_repro.py (spec-kitty#4941), with the real Events
#   services, which order the moves by receipt.
# - No @promise tag: the tag was retired with spec-kitty-qa (28 December 2026);
#   the scenario gates untagged.

@lifecycle
Feature: Recorded work-package decisions are honoured in the order they happen
  As a developer running a Mission with reviewers
  I want the latest decision I record on a work package to be the one that counts
  So that a rejection is never quietly overridden by an earlier approval

  Scenario: A rejection recorded after an approval sends the work package back
    Given a Mission whose work package "WP01" has been approved
    When a reviewer records a rejection of "WP01" after that approval
    Then the work package "WP01" is sent back for rework

  Scenario: A Mission whose work package was rejected after approval is refused at consolidation
    Given a Mission whose work package "WP01" has been approved
    And the mission "demo" has been accepted
    And a reviewer has recorded a rejection of "WP01" after that approval
    And every change in the project is committed
    When I consolidate the Mission
    Then consolidation is refused because "WP01" is not approved

  Scenario: The approval stands when it is the last decision
    Given a Mission whose work package "WP01" has been approved
    And the mission "demo" has been accepted
    And every change in the project is committed
    When I consolidate the Mission
    Then the command succeeds
    And the branch "work" has the file "src/wp01/__init__.py" mentioning "hello from WP01"
