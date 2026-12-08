# Guardrail to test table (spec 19 and 30)

Spec 30 asks that every guardrail has a passing test. Test names are from the test files (716 tests green on 8 Dec 2026). Status: covered = a test named for it; partly = a test touches it, not the whole rule; no test found = no test with a matching name (to be added or accepted as a known gap). Tests are in tests\services and tests\shared.

## 1. Input
| Guardrail | Tests (file: test) | Status |
|---|---|---|
| Size and attachment limits | test_intake: zip_bomb_is_refused, allowed_files_are_read_as_text | partly (no plain email size limit test found) |
| Unsafe file types, strange links | test_intake: attacks_and_bad_files_are_quarantined, secrets_and_links_are_removed | covered |
| Strip hidden text | test_intake: hidden_html_text_is_caught_and_dropped, normal_html_is_not_flagged | covered |
| Repeated, spam, looping emails | test_intake: same_email_is_processed_once, repeating_and_flooding_are_caught | covered |
| Reject non-English | test_looks_english: polite_english_passes, short_direct_english_passes, long_roman_urdu_is_stopped, urdu_script_is_stopped, short_roman_urdu_passes_the_rough_check_by_design | covered (short Roman Urdu passes by design, a known limit) |
| Reject non-inquiry emails | test_intake: input_guard_answer_is_checked_by_code | partly |
| Sender is real | test_intake: a_stranger_cannot_join_a_case, a_spoofed_email_cannot_freeze_the_case, bounce_pauses_the_case | covered |
| Client text is labelled as data | test_attacks_intake: attack_through_the_real_intake | partly (code attacks only; agent attacks need the live run) |
| Hide card numbers, passwords, ID numbers | test_intake: secrets_and_links_are_removed, address_and_text_are_not_stored_readably | partly (telling the client not to send them: no test found) |
| Scan and convert attachments | test_intake: allowed_files_are_read_as_text | covered |
| Stop contacting me | test_intake: special_emails | partly (to check that it covers stop requests) |
| Block repeat spammers | test_intake: repeating_and_flooding_are_caught | covered |

## 2. Behavior
| Guardrail | Tests | Status |
|---|---|---|
| Each agent uses only its own tools | test_auth: agents_have_least_access_and_only_their_case, handoff_agent_needs_a_token_each_time; test_handoff: only_the_handoff_agents_own_key_for_this_case_works | covered |
| Limits on steps, time, tokens | test_discovery: it_stops_after_four_rounds; test_money: negotiation_stops_after_three_rounds; test_srs: internal_rejections_stop_at_three_and_go_to_the_owner, client_changes_stop_at_three_rounds | partly (time and token limits: no test found) |
| No agent changes its own rules | test_matching: ai_cannot_remove_a_rule_flag_and_bad_flags_still_show; test_data: changed_words_are_refused_until_locked_again | partly |
| Catalog and price list read-only | test_data: changed_words_are_refused_until_locked_again, bad_price_data_is_refused, the_lock_file_holds_only_fingerprints; test_matching: entries_have_ids_and_agents_see_no_prices | covered |
| "Needs human check" when unsure | test_alerts_helper: only_needs_human_text_becomes_an_alert; test_back_office_work: unknown_label_goes_to_a_human; test_matching: covered_without_good_proof_becomes_needs_human | covered |
| Cost guardrail (per task, overall, hard stop) | test_llm: cap_blocks_a_call_before_it_is_made, spending_adds_up_and_daily_cap_resets_next_day, warning_near_a_cap; test_clock_config: hard_cap_matches_the_spec | covered |
| Only approved websites | test_guardrail_network: only_three_files_can_reach_the_internet, the_three_allowed_files_exist | covered |
| A2A messages follow the fixed form | test_a2a: every_allowed_type_passes, anything_else_is_rejected, changed_text_and_junk_are_rejected, expired_message_is_rejected; test_a2a_results: anything_else_is_rejected | covered |
| One client's data never leaks to another | test_discovery: cases_do_not_share_memory_and_values_are_encrypted; test_auth: agents_have_least_access_and_only_their_case; test_intake: a_stranger_cannot_join_a_case | covered |
| Learning step saves only approved data | test_after_deal: the_learning_step_saves_only_what_an_allowed_person_enters | covered |
| Out-of-scope list, declined politely | test_matching: risk_rules_flag_warning_signs, risk_rules_leave_normal_requests_alone | partly (polite decline wording: no test found) |

## 3. Output
| Guardrail | Tests | Status |
|---|---|---|
| No technical words | test_data: every_sheet_passes_the_plain_words_checks, the_checks_catch_bad_writing; test_money: template_words_are_plain; test_discovery: the_fixed_email_words_are_plain, bad_questions_never_reach_the_email | covered |
| No price or date promises outside the approved proposal | test_money: proposal_words_must_cover_exactly_the_offer, output_code_checks_block; test_after_deal: reminder_text_is_fixed_and_has_no_price_or_link | covered |
| No internal info (margins, other clients, system details) | test_money: output_code_checks_block; test_srs: a_clean_srs_has_no_code_problems_and_ten_sections | partly (to check what the output code checks block) |
| No invented solutions or features | test_matching: the_four_labels_with_proof_pass, covered_without_good_proof_becomes_needs_human | covered |
| Claims, prices, features checked against the catalog and price list | test_money: prices_match_the_price_list, bad_prices_are_blocked; test_srs: a_changed_price_is_caught | covered |
| Every message says it is from an AI assistant | test_guardrail_gaps: every_fixed_message_says_it_is_from_an_ai_assistant | covered |
| Polite tone | test_discovery: questions_become_a_polite_draft_with_not_sure | partly |
| No agent reveals its instructions | test_guardrail_network: a_reply_that_leaks_the_secret_marker_is_blocked | covered (the live agent attacks are still to run) |
| Checker uses a different model from the writer | test_money: reviewer_uses_a_different_model_than_the_writer | covered |
| Proposal states validity and that it is not a contract | test_money: proposal_pdf_has_every_required_part_and_only_quote_amounts | partly (to check) |
| Client can ask for a human at any time | test_guardrail_gaps: the_client_can_ask_for_a_person_at_any_time | covered |

## 4. Tools
| Guardrail | Tests | Status |
|---|---|---|
| Send, repo, calendar need approval first | test_handoff: nothing_runs_without_the_right_approval; test_approvals: an_offer_cannot_go_out_without_the_price_approval; test_accepted: nothing_before_the_client_approves; test_auth: token_works_once_for_exactly_that_item | covered |
| Allowed recipients, private-only repos fixed by code | test_handoff: the_agent_cannot_choose_names_paths_or_make_things_public, the_fakes_refuse_public_or_foreign_repos_and_overwrites, real_github_client_sends_only_private_and_checks_the_answer, real_github_refuses_a_repo_that_is_not_private_or_not_ours, real_calendar_uses_the_one_calendar_and_finds_by_marker | covered |
| Each action happens once, even after crash or retry | test_handoff: running_it_again_makes_no_duplicates_and_the_package_is_locked, a_failed_step_is_finished_on_restart_never_repeated, a_crash_after_creating_but_before_noting_is_found_not_repeated; test_kill_recovery: crash_then_retry_runs_the_work_exactly_once; test_ready_actions: approved_draft_is_sent_once | covered |
| Daily limits on emails and actions | test_approvals: only_three_codes_per_offer; test_intake: repeating_and_flooding_are_caught | partly (no daily email or action limit test found) |
| Short-lived minimum-access logins | test_approvals: code_expires_after_15_minutes_and_a_new_one_replaces_it; test_auth: token_expires, sessions_time_out; test_dashboard: idle_logout | covered |
| Preview before every action | test_approvals: differences_from_the_last_version_are_shown, queue_shows_reasons_differences_and_urgent_first | partly |
| Undo where possible | test_management: an_owner_can_unblock_a_sender_and_it_is_logged, the_page_offers_unblock_for_a_blocked_sender | partly (only a sender block can be undone; sent mail, GitHub repos and issues, and Calendar events cannot) |
| First email to a new address needs approval | test_front_desk_loop: new_client_gets_consent_notice_queued; test_intake: consent_notice_needs_a_human_and_sends_once; test_clients_intake: first_email_reaches_consent | covered |
| Emails only to the verified client address, no cc or bcc | test_guardrail_gaps: mail_goes_only_to_the_verified_address_with_no_copies | covered |

## For all guardrails
| Guardrail | Tests | Status |
|---|---|---|
| Fail safe (stop and ask a human) | test_llm: wrong_form_gets_one_retry_then_a_human, all_providers_down_pauses_and_alerts; test_money: reviewer_fails_safe; test_after_deal: scope_watcher_only_suggests_and_unsure_is_the_fallback | covered |
| Changing a guardrail needs a second person and is logged | test_auth: four_eyes_also_covers_earlier_versions, staff_change_needs_a_second_owner_and_keeps_one_owner; test_money: price_approval_belongs_to_the_owner_with_four_eyes | partly (prompt, model and guardrail change control by file is not built) |
| Every block is logged | test_audit: personal_details_and_secrets_are_hidden, viewing_the_log_is_recorded; test_management: modes_are_logged_and_read_fresh | partly |
| Release gate, kill switch, audit chain | scripts\release_gate.py (docs\results\release_gate.json); test_auth: emergency_stop_halts_everything_at_once; test_audit: chain_break_is_detected, cutting_the_end_is_detected; test_management: a_changed_audit_log_turns_health_red | covered |

## Gaps to decide
No test found: none. Partly: undo (only a sender block can be undone), size limit, time and token limits, daily email limit, telling the client not to send secrets. Each gap is either a new test (needs Ayan's OK) or a line in the report under known limits.