# Vice Custom → small Linux save editor: keep / remove plan

Baseline commit `b21d3e2c` (v1.1.81). Work on branch `linux-save-editor`.
Final tree: `vicecustom/` (`core/`, `api.py`, `cli.py`, `gui.py`), `tests/`,
`pyproject.toml` (one command: `vicecustom`), `README.md` (<60 lines),
`LICENSE`, `NOTICE`, `CREDITS.md`, `KEEP_REMOVE.md` (this file, kept as the record).

## Baseline (step 1)

Run before any change. The repo `.venv` has no pytest, so the run used system
Python 3.14.11 / pytest 9.1.1 / cryptography 50.0.2 (newer than the pinned
`cryptography>=41,<45`) on the untouched tree:

    158 failed, 2693 passed, 264 skipped, 41 errors, 42907 subtests passed in 285.66s

(The task brief's earlier run on the same commit with a different environment saw
119 failed, 23 errors, 2750 passed, 266 skipped; the difference is environment, e.g.
Node/jsdom availability for the JS-string tests.)

Failing/erroring test names at baseline (175):

```
tests/test_autosave_which_save.py::Page::test_badges_in_the_bar_the_picker_and_the_copy_panel
tests/test_backends.py::AppBackendEndpointsTests::test_backend_settings_hot_reload_and_needs_signin_gate
tests/test_calm_page_152.py::CalmPage::test_every_text_in_every_language
tests/test_calm_page_152.py::CalmPage::test_folds_are_kept_across_starts
tests/test_calm_page_152.py::CalmPage::test_musts_are_short_with_why
tests/test_carpics_155.py::Wiring::test_every_car_picture_goes_through_gaPic
tests/test_carpics_155.py::Tools::test_recipes
tests/test_charlooks_port.py::CharLooksPortTests::test_mud_park_party_custom_skin_hair_and_outfits_in_one_save
tests/test_empty_slot_153.py::Page::test_translated_in_all_12
tests/test_encrypted_saves.py::NeedsSignIn::test_worker_alone
tests/test_exp_top_1531.py::Wardrobe::test_the_switch_is_at_the_top
tests/test_exp_top_1531.py::Find::test_find_reaches_each_switch
tests/test_failover.py::PreflightReachable::test_backend_reachable
tests/test_gamenames.py::Table::test_every_name_is_for_an_item_save_garage_knows
tests/test_gamenames.py::DisplayOnly::test_only_page_views_read_the_table
tests/test_garage_add_block.py::Page::test_the_reason_named
tests/test_garage_editor3d.py::ThePage::test_editor_and_request
tests/test_garage_editor3d.py::TheShowroom::test_owner_review_fixes
tests/test_garage_mods_155.py::Tables::test_shop_slots
tests/test_garage_plates.py::Plates::test_refusals
tests/test_garage_plates.py::Plates::test_text_of_the_bytes
tests/test_garage_police_alias_cr5013.py::PageSendsTheLook::test_replace_pick_and_edit
tests/test_garage_police_section.py::ThePage::test_readme
tests/test_garage_police_variants.py::TheWords::test_readme_and_credits
tests/test_garage_stance_fuel.py::ShowroomUIContract::test_icons_and_studio_markers_and_css
tests/test_garage_standout.py::Standout::test_page_text_in_every_language
tests/test_garage_standout.py::Standout::test_the_generator_gives_the_module
tests/test_garmentfamilies.py::DisplayOnly::test_only_the_catalogue_view_reads_it
tests/test_garmentnames_i18n.py::Page::test_display_only
tests/test_givetools.py::Wired::test_app_and_page
tests/test_guns_experimental_switch.py::Page::test_gun_adds_wait_for_the_switch
tests/test_guns_experimental_switch.py::Page::test_translated
tests/test_guns_finish_only.py::Page::test_the_page_names_them
tests/test_guns_finish_only.py::Page::test_translated
tests/test_guns_standout.py::Table::test_every_standout_weapon_has_its_own_award
tests/test_guns_standout.py::Page::test_behind_the_switch_and_translated
tests/test_map_153.py::EngineLists::test_doubloons_list_the_found_numbers
tests/test_map_153.py::Page::test_every_new_text_in_every_language
tests/test_mid_edit_stability.py::MidEditStabilityTests::test_idle_watch_skipped_under_windows_desktop_shell
tests/test_mid_edit_stability.py::MidEditStabilityTests::test_last_seen_updated_on_get_and_post
tests/test_nopaws.py::TheWords::test_readme
tests/test_nopaws.py::TheWords::test_the_page_says_it_and_every_language_has_it
tests/test_oe_code_placeholder.py::Placeholder::test_no_real_code
tests/test_outfit_layers.py::Page::test_new_text_in_every_language
tests/test_outfit_layers.py::Page::test_the_copied_code_stays_in_add_piece_by_code
tests/test_outfit_slots_shared.py::Wiring::test_button_says_what_it_does_and_why_not
tests/test_people_153.py::PeopleSections::test_find_a_feature_follows
tests/test_people_153.py::PeopleSections::test_lucia_and_jason_side_by_side
tests/test_people_153.py::PeopleSections::test_no_em_dash_in_the_new_texts
tests/test_platforms_api.py::PlatformApi::test_status
tests/test_platforms_api.py::PlatformApi::test_the_player_says_where_a_save_is_from
tests/test_problem_cards.py::Mapping::test_backup_service_refusals_and_a_changed_ps5_are_named
tests/test_problem_cards.py::Mapping::test_every_refusal_of_the_save_path_has_a_card
tests/test_problem_cards.py::Mapping::test_the_card
tests/test_problem_cards.py::Mapping::test_the_ps5s_answers_are_named
tests/test_problem_cards.py::EveryTextInEveryLanguage::test_every_card_text_in_every_language
tests/test_profile_force.py::ProfileForce::test_the_page_offers_the_override_translated
tests/test_progress_155.py::Page::test_wired_in_and_translated
tests/test_range_rewards_152.py::RangeRewards::test_engine_docstring
tests/test_range_rewards_152.py::RangeRewards::test_readme_credits
tests/test_range_rewards_152.py::RangeRewards::test_translated
tests/test_rd3_money_153.py::InsideTheSections::test_guns_grouped_by_type
tests/test_rd3_money_153.py::InsideTheSections::test_money_keeps_every_control
tests/test_rd3_money_153.py::InsideTheSections::test_one_big_action_each
tests/test_rd3_steps.py::Steps::test_teleport_map_first_and_fix_buttons
tests/test_recovery.py::DownloadTests::test_a_download_that_saved_no_files_ends_as_download_failed
tests/test_redesign_153.py::TaskFirstEdit::test_every_new_text_in_every_language
tests/test_redesign_153.py::TaskFirstEdit::test_find_results_under_node
tests/test_redesign_153.py::TaskFirstEdit::test_open_a_save_is_a_button_on_connect_and_download
tests/test_redesign_153.py::TaskFirstEdit::test_save_header_and_section_bar
tests/test_redesign_153_completion.py::Completion::test_translated
tests/test_regions_159.py::Worker::test_a_single_save_folder_is_downloaded_without_a_question
tests/test_regions_159.py::Worker::test_a_title_the_ps5_names_gta_vi_is_offered_by_its_id
tests/test_regions_159.py::Worker::test_an_account_with_two_copies_needs_the_copy
tests/test_regions_159.py::Worker::test_each_account_and_copy_is_a_choice_and_only_the_chosen_one_is_downloaded
tests/test_regions_159.py::Worker::test_one_account_with_two_copies_is_asked_too
tests/test_regions_159.py::Worker::test_the_requested_owner_and_title_skip_the_question
tests/test_regions_159.py::Choice::test_the_download_keeps_the_chosen_copy
tests/test_remove_other_character.py::PageShowsSaveForARemoval::test_a_removal_alone_is_an_unsaved_edit
tests/test_retry_decrypt.py::RetryDecryptTest::test_api_guards_and_empty_error
tests/test_retry_decrypt.py::RetryDecryptTest::test_reuses_already_decrypted_slot_on_partial_retry
tests/test_retry_decrypt.py::RetryDecryptTest::test_uses_downloaded_account_not_first_gta_entry
tests/test_save_errors.py::EveryCodeHasWords::test_every_save_code_has_an_err_entry
tests/test_save_errors.py::EveryCodeHasWords::test_the_scan_finds_the_outfit_editor_codes
tests/test_savebtn_153.py::Wiring::test_every_language
tests/test_savebtn_153.py::Wiring::test_no_confirm_on_the_way_to_a_save
tests/test_scroll_kept.py::ScrollKept::test_render_keeps_the_panels_scroll
tests/test_send_back_hints.py::NoFilesTests::test_its_texts_in_every_language
tests/test_send_back_hints.py::NoFilesTests::test_the_page_leads_with_deleting_the_save
tests/test_send_back_hints.py::LocalIPv6Tests::test_its_texts_in_every_language
tests/test_send_guidance.py::AutosaveEdits::test_said_at_save_and_at_send
tests/test_sendback_edits_arrive.py::Arrive::test_all_saves_two_at_once_through_the_race
tests/test_sendback_edits_arrive.py::Arrive::test_backup_service_when_garlicsaves_fails
tests/test_sendback_edits_arrive.py::Arrive::test_cloud_repack_after_an_edit
tests/test_sendback_edits_arrive.py::Arrive::test_copy_to_other_saves
tests/test_sendback_edits_arrive.py::Arrive::test_normal_autosave
tests/test_sendback_edits_arrive.py::Arrive::test_normal_manual_save
tests/test_sendback_edits_arrive.py::Arrive::test_save_edits_to_all_saves
tests/test_sendback_edits_arrive.py::Arrive::test_second_edit_of_the_same_save
tests/test_sendback_edits_arrive.py::Arrive::test_slow_backup_race_garlicsaves_wins
tests/test_sendback_edits_arrive.py::Arrive::test_slow_garlicsaves_race_backup_wins
tests/test_sendback_edits_arrive.py::Arrive::test_the_slot_cache_never_gives_the_unedited_image
tests/test_sendback_overlap.py::Overlap::test_the_page_words_are_translated
tests/test_sidemissions.py::Catalog::test_module_is_the_generator_output
tests/test_story_items.py::Catalogue::test_matches_the_tool
tests/test_teleport.py::Grid::test_the_grid
tests/test_teleport.py::PageAgrees::test_same_heights_as_the_engine
tests/test_teleport.py::MapFiles::test_sizes_and_names
tests/test_teleport.py::Page::test_csp
tests/test_thumbs_tb3_1531.py::Wiring::test_css_block_at_the_end
tests/test_thumbs_tb3_1531.py::Wiring::test_every_garment_picture_is_readable_and_zoomed
tests/test_updater_windows.py::PackageBuildJsonTests::test_build_json_includes_relay_token_only_when_present
tests/test_updater_windows.py::BootstrapEndToEndTests::test_busy_port_logs_waiting_reason
tests/test_updater_windows.py::BootstrapEndToEndTests::test_other_instance_lock_logs_waiting_reason
tests/test_updater_windows.py::BootstrapEndToEndTests::test_staged_update_installs_and_copies_relay_token
tests/test_v166_features.py::AssetCacheTests::test_fetch_pins_https_on_redirects
tests/test_vehicle_share.py::Api::test_every_share_code_has_words_on_the_page
tests/test_vehicle_share_page.py::Languages::test_every_share_message_is_translated
tests/test_viewer3d_quality_172.py::ThePage::test_every_language
tests/test_viewer3d_quality_172.py::ThePage::test_guard_keeps_edits_before_marking_and_falls_back
tests/test_viewer3d_quality_172.py::ThePage::test_wiring
tests/test_wardrobe_redesign_153.py::WardrobeRedesign::test_the_parts_keep_their_ids_and_actions
tests/test_winfirewall.py::PageText::test_in_every_language
tests/test_xbox_arch_report.py::LauncherStartsAsArm64::test_broker_start_goes_through_run_launcher_and_reports_it
tests/test_xbox_arm_details.py::Page::test_messages
tests/test_xbox_broker_160.py::Page::test_in_every_language
tests/test_xbox_cloud.py::SecurityFixes::test_broker_scripts
tests/test_xbox_cloud.py::WayBackText::test_page_and_every_language
tests/test_xbox_cloud.py::WayBackText::test_readme
tests/test_xbox_errors.py::Messages::test_broker_script_names_its_reasons
tests/test_xbox_errors.py::Messages::test_classify_only_returns_known_codes
tests/test_xbox_place_152.py::PlaceInSlot::test_dispatch_names_the_action
tests/test_xbox_place_152.py::Page::test_page_and_every_language
tests/test_xbox_save_153.py::Page::test_every_language
tests/test_carpics_155.py::Pictures::test_drawn_with_both_sizes
tests/test_carpics_155.py::Pictures::test_each_row_finds_its_picture
tests/test_carpics_155.py::Pictures::test_manifest_checked
tests/test_garage_standout_room_186.py::StandoutRoom::test_full_standard_garages_say_why
tests/test_garage_standout_room_186.py::StandoutRoom::test_moving_frees_a_standard_spot
tests/test_garage_standout_room_186.py::StandoutRoom::test_never_parking_without_experimental
tests/test_garage_standout_room_186.py::StandoutRoom::test_picks_in_the_standard_spots_can_move
tests/test_garage_standout_room_186.py::StandoutRoom::test_standout_picks_stay
tests/test_garage_standout_room_186.py::StandoutRoom::test_the_button_is_handled
tests/test_savebtn_153.py::SaveClick::test_a_second_click_starts_no_second_save
tests/test_savebtn_153.py::SaveClick::test_an_exception_is_said_with_its_details
tests/test_savebtn_153.py::SaveClick::test_another_job_running_is_said
tests/test_savebtn_153.py::SaveClick::test_failed_requests_are_said
tests/test_savebtn_153.py::SaveClick::test_nothing_to_save_is_said
tests/test_savebtn_153.py::SaveClick::test_questions_are_asked_in_the_bar_not_with_confirm
tests/test_savebtn_153.py::SaveClick::test_the_outfit_check
tests/test_sendback_sim.py::SendBack::test_5xx
tests/test_sendback_sim.py::SendBack::test_5xx_once
tests/test_sendback_sim.py::SendBack::test_both_at_once
tests/test_sendback_sim.py::SendBack::test_cancel
tests/test_sendback_sim.py::SendBack::test_fast
tests/test_sendback_sim.py::SendBack::test_garlicsaves_down
tests/test_sendback_sim.py::SendBack::test_long_queue_position
tests/test_sendback_sim.py::SendBack::test_opted_out
tests/test_sendback_sim.py::SendBack::test_relay_429
tests/test_sendback_sim.py::SendBack::test_relay_busy
tests/test_sendback_sim.py::SendBack::test_relay_down
tests/test_sendback_sim.py::SendBack::test_relay_without_status
tests/test_sendback_sim.py::SendBack::test_slow_queue
tests/test_sendback_sim.py::SendBack::test_stuck
tests/test_sendback_sim.py::SendBack::test_submit_hang
tests/test_sendback_sim.py::SendBack::test_the_next_save_in_an_outage_goes_to_the_backup_first
tests/test_sendback_sim.py::SendBack::test_timeout
tests/test_sendback_sim.py::SendBack::test_wrong_result
tests/test_vehicle_share_page.py::Target::test_a_free_garage_spot_is_picked_over_parking
tests/test_vehicle_share_page.py::Target::test_as_the_plan_changes
tests/test_vehicle_share_page.py::Target::test_cars_to_replace
tests/test_vehicle_share_page.py::Target::test_garages_full_picks_nothing
tests/test_vehicle_share_page.py::Target::test_in_the_order_add_a_car_fills_garages
tests/test_vehicle_share_page.py::Target::test_only_garages_the_save_owns
tests/test_vehicle_share_page.py::Target::test_parking_targets
```

## Keep (moved to `vicecustom/core/`, logic unchanged)

The import closure of `savedit` + `money` + `localorigin` + `platforms` +
`xboxsave` + `savekeys` + `checklist` (123 modules; traced with AST incl. lazy
imports inside functions — `savedit.apply` reaches most of them):

- Save format/crypto: `xboxsave.py` (Xbox-format ASAV — VIctory/VODKA/Whiplash use
  it too; MIT notice kept), `platforms.py` (NOT Xbox-only: container folders,
  manifests, `make_asav`/`newest`; its zip/profile/cloud helpers become unused but
  the file is kept whole so written bytes cannot drift), `savekeys.py` (readable
  stat/field names, not encryption keys), `encsave` NOT kept (PS5-only).
- Origins/write safety: `localorigin.py` (backup first, temp folder + `os.replace`,
  read-back verification — unchanged except Linux game-process guard and Linux
  folder candidates).
- Edit engine: `savedit.py`, `money.py`, and every module `savedit.apply` lazily
  imports (`garage*`, `guns`, `items`, `consumables`, `ammo`, `outfits`,
  `outfiteditor`, `equip`, `barber`, `tattoos`, `charlooks*`, `npc*`, `world`,
  `player`, `levels`, `growth`, `fog`, `radio`, `phonecontacts`, `charstate`,
  `worldstate`, `phonecustom`, `teleport`, `npcswap`, completion parts:
  `compendium`, `discovery`, `challenges`, `gyms`, `activities`, `activities2`,
  `robberies`, `fencing`, `hoops`, `vehicles_compendium`, `gangs`,
  `collectibles2`, `tasks`, `sidemissions`, `socialposts`, `storyfixes`,
  `hideoutwatches`, `heistprep`, `checklist`, `savebrowse` (raw edits), plus all
  data tables they import (`*data.py`, `charlookscache.py`, `gamenames.py`, … —
  generated, not hand-edited).
- Data files the engine reads by path: `engine/bodysliders.json` →
  `vicecustom/core/bodysliders.json`; `ui/map/ground.bin.gz` →
  `vicecustom/core/ground.bin.gz` (teleport grid; `teleport.GRID_FILE` path-only
  change). `standout.ART` pictures are UI-only; `picture()` then returns `None`.
- `LICENSE`, `NOTICE`, `CREDITS.md`, all copyright headers, observed-save comments.

## Extracted from `app.py` / `ui/app.js` before deletion (step 3, into `core/patch.py`)

From `app.py`:
- `patch_edits` validation/normalisation: money `stacks`/`repair` must be bool,
  money `from` ∈ `money.PENDING_SENDERS`; `completion` filtered to
  `savedit.COMPLETION_KEYS`; `world` filtered to `WORLD_KEYS` (moved with the
  constant); per-part object checks; `fixVariants`/`magazineStyles` bool-or-object.
- `patch_prepare` effects that change written bytes / whether anything is written:
  empty log → `no_change`; Autosave edited JSAV longer than `savedit.AUTOSAVE_MAX`
  → refused; `money.repad` of the edited JSAV before writing (local-origin path).
- `platform_percent` (checklist overall %, header fallback) — used by the old
  local-origin send-back call.
- `xbox_keys` / `xbox_install_keys`: parse + fingerprint-verify the user-supplied
  key file. Downloading (`xbox_fetch_keys`) is dropped.
- `local_origin_custom_paths`/`local_origin_remember` semantics: remembered manual
  folders (max 8) in config.

From `ui/app.js`: no numeric limit lives only in JS — caps come from server/engine
reads (`money.scan` item `max`, `consumables.read` per-item `max`,
`world.HEALTH_MAX`, `savedit.AMMO_FULL`/`AMMO_MAX`, stat `TYPE_RANGE`). The JS-side
compositions that affect bytes are the presets/quick actions, reimplemented in
`api.py` as named edit builders: garage fleet (`repairAll`/`refuelAll`/`cleanAll`),
consumables `all`, ammo full loads. Anything else found during extraction is listed
in the extraction commit message.

## Linux changes (behaviour additions, no byte changes to saves)

- `localorigin.running_game_processes()`: was Windows-only (returned `[]` on Linux,
  so the write-while-running guard was OFF). Now also reads `/proc/*/cmdline`
  (not `comm`, which truncates), matching the existing `GAME_PROCESSES` basenames
  in any argv token — covers Wine/Proton launches (`Z:\…\vodka.exe`). Tested
  against a fake `/proc` tree.
- `localorigin.default_candidates()`: keeps `*_DATA_DIR` overrides and Windows
  `APPDATA`/`LOCALAPPDATA` when present; adds `$WINEPREFIX`, `~/.wine`, and Steam
  `compatdata/*/pfx` (+ `$STEAM_COMPAT_DATA_PATH`) prefixes, mapping
  `drive_c/users/*/AppData/{Roaming,Local}` to the same Windows defaults.
  Manual folder (picker / `--origin`) always allowed and remembered.
  Your saves (told 2026-12-22): `/home/tsuchinoko/games/Larp/data/7952987A` —
  use folder picker, `--origin /home/tsuchinoko/games/Larp/data`, or
  `VICTORY_DATA_DIR=/home/tsuchinoko/games/Larp/data`.
- Paths: old Windows defaults were `APPDATA`/`LOCALAPPDATA`-built; on Linux all
  paths are case-sensitive (no `normcase` folding beyond what the code already did
  for dedup keys — `_norm_key` still applies `os.path.normcase`, a no-op on Linux).
- XDG storage: config + keys → `$XDG_CONFIG_HOME/vicecustom/` (`~/.config/vicecustom/`),
  backups → `$XDG_DATA_HOME/vicecustom/backups/` (`~/.local/share/vicecustom/backups/`).
  Old storage: `<data>/xbox/keys.json`, `<data>/backups/local-pc/`,
  `<data>/config.json` (`localOriginPaths`), where `<data>` was
  `%LOCALAPPDATA%\ViceCustom` (Windows desktop), `~/Library/Application Support/ViceCustom`
  (macOS), `$XDG_DATA_HOME/ViceCustom` (Linux desktop) or repo `data/` (source run).

## Remove

- PS5 transfer + `vendor/`, GarlicSaves (`garlic.py`), local/relay workers
  (`localworker.py`, `relayworker.py`, `workers/`), Velocity (`velocity.py`),
  encrypted PS5 images (`encsave.py`), Xbox console/cloud (`xbox_cloud/`,
  `backends.py`, `cloudcheck.py`), platform zip import/export and conversion
  (the `app.py` endpoints; `platforms.py` itself stays, see Keep),
  `website/`, showcase/sharing (`showcase.py`, `avatarshare.py`, `outfitshare.py`;
  `vehicleshare.py` stays only because `garage.py` imports it for shared-car edits),
  streamer mode (app-only), updater (`updater.py`, `bootstrap.py`, `ed25519.py`),
  3D previews/downloads (`models3d*.py`, `packs3d.py`, `studio.py`, `assetcache.py`,
  `mmhq.py`(check), UI art), translations (`garmentnames_i18n.py`), `ui/`,
  `launcher/`, Windows/macOS support (`winfirewall.py`, scripts, `.github/workflows`),
  `dev_notes/`, screenshots/assets, `docs/`, `scripts/`, `tools/`, `data/` runtime.
- Engine modules only the web app used: `app.py`, `main.py`, `drafts.py`,
  `recentsaves.py`, `copyedits.py`, `reapply.py`, `slotreuse.py`, `savetimes.py`,
  `gtatitles.py`, `garments.py`, `itemcode.py`, `houserepairs.py`, `moddedlooks.py`,
  `trophydata.py`, `wardrobecheck.py` (full drop list = closure complement, 36 files).
- Tests: JS-string/Node/browser tests and tests for removed features;
  save-behaviour tests kept (imports retargeted to `vicecustom.core`).

## Characterization (step 2, recorded on untouched code, fake clock fixed)

Via `savedit.apply` on synthetic saves (`tests/synth.py` builders), repeated runs
identical. Golden SHA-256 of outputs (pre-move; must match post-move):

- money cash edit: `f5f5d0008b8488df8ddc91114105cdf9645a450ee1e048fbe453224c983cdcbe`
- consumables `all` (both) + pistol ammo to 100: `9396feeb7f532ff6f3288dd87e23c022d60490c70923b1540ec4dde147c18a17`
- generic int32 stat edit: `66f344b52c69c063bec51d7d3642ba75e3048bc63b594d8ee4e400fcfe085147`
- AES round-trip (`xboxsave.encode`/`decode`, made-up keys, `newest(now=1700001000)`):
  `87036e91399a10004a6ea4ab2809c80a6ff8c62c386e7d1fa511517217a000da`;
  `platforms.slot_files(asav)['1']`: `ae2376cac868499456a67deb511187f35bced844bcb56c0f1ec4673640cc4d9d`

## Known bug reported, not silently fixed

`localorigin.restore_origin_backup` removes only the `v<newVersion>` the editor
wrote. If the game saved again afterwards (writing `v<newVersion+1>` or later),
restore deletes the editor's version but the game's newer version still wins on
next load — the pre-edit state does not come back. Kept as-is; documented in README.

## Must not change

Written bytes for same input+edits (golden hashes above); `localorigin` write
safety (backup → temp folder → `os.replace` → read-back verify); `LICENSE`/`NOTICE`/
`CREDITS.md`/headers; README line “Based on Save Garage by NotHGM
(https://github.com/NotHGM/save-garage)”; About dialog with Credits;
`vicecustom --version` + modified/unofficial statement; observed-save comments.
