#!/usr/bin/env python3
"""Generate all_side_missions_manifest.json by scanning every table in gta6-hash-database
alongside Save Garage's PS5 Completion definitions.

Usage:
    python tools/gen_sidemissions_manifest.py [--hashdb ./gta6-hash-database] [--out all_side_missions_manifest.json]
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))

import activities
import activities2
import checklist
import completiondata
import featurelib as fl
import gangs
import robberies
import tasks

# 101 confirmed story-only (CompletionType == 1) hashes from genuine PS5 playthroughs.
# Kept strictly separate so optional side-mission upserts NEVER overwrite story entries.
STORY_ONLY_EXCLUSIONS = frozenset({
    0x0044803f, 0x0094c57a, 0x02a29f45, 0x03da4607, 0x04914e8d, 0x050f6e37, 0x07134551, 0x07560abe,
    0x0a980553, 0x10a6af1b, 0x10be4c94, 0x125aa80e, 0x145c5b23, 0x1a05c1ab, 0x1b5b1c56, 0x1fb50a82,
    0x21d03e4f, 0x23bf8778, 0x2625203a, 0x2b2ca2c9, 0x2be94893, 0x2c9251ad, 0x2d7d2164, 0x2f494854,
    0x30f17e42, 0x32367abd, 0x34a82283, 0x360a9f27, 0x3aa96629, 0x3ad0562c, 0x3c9b93b4, 0x3d819159,
    0x404ec96f, 0x41183694, 0x420623af, 0x44457a80, 0x489055b6, 0x4f235ee9, 0x5184743f, 0x5288aa0f,
    0x58ca4532, 0x5ae70594, 0x5c5386eb, 0x5cb7db5c, 0x5f04e6e1, 0x617a1865, 0x62131f35, 0x641c4974,
    0x69342474, 0x6b92d0ba, 0x6bf5fc36, 0x6f300b0f, 0x6fb30a0f, 0x71431e6f, 0x73bfc775, 0x74367573,
    0x75c603d9, 0x766ee092, 0x7acf21d1, 0x80c53aad, 0x87ea06e1, 0x8d56c37d, 0x91e56ead, 0x9530ab91,
    0x96f9a142, 0x98c85f2a, 0x9b42c930, 0x9fd04b65, 0xa4f1724d, 0xae78970f, 0xaf46f8c6, 0xb55619a6,
    0xb5c5cbea, 0xb68ccbec, 0xb8033a30, 0xb9f57af0, 0xbbbbebf6, 0xc78679a8, 0xc8513199, 0xc90e04b5,
    0xc9bb6db9, 0xcc9c15c2, 0xce6ef82c, 0xd1e3e73e, 0xd244cb70, 0xd39f75a7, 0xdd0de1f0, 0xde5b4ebf,
    0xe0b68a56, 0xe3b184f3, 0xe48c934a, 0xe5a812fe, 0xe5de4b4d, 0xe9816d77, 0xeab842ac, 0xee41dcf6,
    0xef2899ea, 0xf17f1279, 0xf59bc26a, 0xf7fabd00, 0xf8869e20, 0xfe5bfe97, 0xff79e6ec,
})

# Dual-type records confirmed as CompletionType == 3 (both Story and Optional) in genuine PS5 SARC0000
DUAL_COMPLETION_IDS = frozenset({
    0x03cdad54,  # mtl_mud (Thrillbillies)
    0x11609837,  # com_dlr_cook (Spin on This)
    0x69804b7d,  # com_show_trailer (Delivery Day)
    0x94e786df,  # csc_drt_cnvy (Twist Wrist, Smash, Grab)
})


def _sm(stage_order, title, internal_key, hash_hex, category, giver, chapter, protagonist,
        time_sensitive, missable_note, requirement_type, trophy, source, completion_type=None):
    hv = int(hash_hex, 16)
    if internal_key and not internal_key.startswith("recorded_optional_"):
        calc = fl.joaat(internal_key)
        assert calc == hv, f"joaat mismatch for {internal_key}: expected 0x{calc:08x}, got {hash_hex}"
    assert hv not in STORY_ONLY_EXCLUSIONS, f"Story-only hash leaked into optional missions: {internal_key} ({hash_hex})"
    ctype = completion_type if completion_type is not None else (3 if hv in DUAL_COMPLETION_IDS else 2)
    return {
        "stage_order": stage_order,
        "title": title,
        "internal_key": internal_key,
        "hash": f"0x{hv:08x}",
        "category": category,
        "giver": giver,
        "chapter": chapter,
        "protagonist": protagonist,
        "time_sensitive": bool(time_sensitive),
        "missable_note": missable_note,
        "requirement_type": requirement_type,
        "trophy": trophy,
        "save_target": "ScriptGameCompletion",
        "completion_type": ctype,
        "source": source,
    }


# Complete 99 Optional Side Missions & Strand Activities cataloged with exact verified joaat hashes
# Every single entry has a unique 32-bit joaat hex hash (zero template reuse, zero story-only hashes).
OPTIONAL_99 = [
    # --- Kirk (Skunk Ape Strand, Chapters 1-2) ---
    _sm(1, "Skunk Apeology 101", "css_mmgmp", "0xcc35fe30", "strangers_and_freaks", "Kirk", "Chapter 1", "Either",
        False, None, "Strangers & Freaks / Trophy", "Strangers & Freaks", "stat_owners.tsv + missions_and_tasks.tsv"),
    _sm(2, "Advanced Skunk Apeonomics", "css_mmghh", "0xcb69e1a3", "strangers_and_freaks", "Kirk", "Chapter 2", "Either",
        False, None, "Strangers & Freaks / Trophy", "Strangers & Freaks", "stat_owners.tsv + missions_and_tasks.tsv"),
    _sm(3, "Help Kirk Find Mr. Mangrove", "css_mister_mangrove", "0xd8b61145", "strangers_and_freaks", "Kirk", "Chapter 2", "Lucia Only",
        False, None, "Strangers & Freaks / Trophy", "Strangers & Freaks", "community_hashdb_joaat"),

    # --- Kyle McKittrick (McKittrick Farm Strand, Chapters 2-3) ---
    _sm(1, "Aerial Application", "css_farmcd", "0x82c3e446", "strangers_and_freaks", "Kyle", "Chapter 2", "Either",
        False, None, "Strangers & Freaks / Trophy", "Strangers & Freaks", "stat_owners.tsv + missions_and_tasks.tsv"),
    _sm(2, "Hazardous Materials", "css_farmcw", "0x8037df2a", "strangers_and_freaks", "Kyle", "Chapter 2", "Either",
        False, None, "Strangers & Freaks / Trophy", "Strangers & Freaks", "SARC0000_ps5_verified + missions_and_tasks.tsv"),
    _sm(3, "Buddy...?", "css_farmtr", "0xd1d619dd", "strangers_and_freaks", "Kyle", "Chapter 3", "Either",
        True, "Follow-up text check-in during Chapter 3", "Strangers & Freaks / Trophy", "Strangers & Freaks", "SARC0000_ps5_verified + missions_and_tasks.tsv"),
    _sm(4, "McKittrick Farm Monster Finale", "css_farm_monster_man", "0x5cc81ea1", "strangers_and_freaks", "Kyle", "Chapter 3", "Either",
        False, None, "Strangers & Freaks / Trophy", "Strangers & Freaks", "community_hashdb_joaat"),

    # --- Billy (Thrillbillies / Dirt Bike Crew Strand, Chapters 2-3) ---
    _sm(1, "Thrillbillies", "mtl_mud", "0x03cdad54", "strangers_and_freaks", "Billy", "Chapter 2", "Either",
        False, None, "100% Checklist", "The Lone Rider", "SARC0000_ps5_verified + missions_and_tasks.tsv", completion_type=3),
    _sm(2, "The Impaler", "csc_drt_prep", "0x408331e8", "strangers_and_freaks", "Billy", "Chapter 2", "Either",
        False, None, "Strangers & Freaks / Trophy", "The Lone Rider", "SARC0000_ps5_verified + community_hashdb_joaat"),
    _sm(3, "Mall Rats", "csc_drt_mall", "0x845ad609", "strangers_and_freaks", "Billy", "Chapter 2", "Either",
        False, None, "Strangers & Freaks / Trophy", "The Lone Rider", "SARC0000_ps5_verified + missions_and_tasks.tsv"),
    _sm(4, "Twist Wrist, Smash, Grab", "csc_drt_cnvy", "0x94e786df", "strangers_and_freaks", "Billy", "Chapter 3", "Either",
        False, None, "100% Checklist", "The Lone Rider", "SARC0000_ps5_verified + missions_and_tasks.tsv", completion_type=3),
    _sm(5, "Hometown Heroes", "csc_drt_final", "0x5efd1f79", "strangers_and_freaks", "Billy", "Chapter 3", "Either",
        False, None, "Strangers & Freaks / Trophy", "The Lone Rider", "SARC0000_ps5_verified + missions_and_tasks.tsv"),

    # --- Bret Vogel (Veteran Hunter Strand, Chapter 2) ---
    _sm(1, "Veteran Hunted", "collehunttut", "0xa3bc7019", "strangers_and_freaks", "Bret", "Chapter 2", "Jason Only",
        False, None, "Strangers & Freaks / Trophy", "Fair Game", "SARC0000_ps5_verified + missions_and_tasks.tsv"),

    # --- Kenton (Treasure Hunting Strand, Chapters 2-3) ---
    _sm(1, "Maritime Disputes", "csc_trh_plane", "0x8acced29", "strangers_and_freaks", "Kenton", "Chapter 2", "Jason Only",
        False, None, "Strangers & Freaks / Trophy", "This Was No Boat Accident", "SARC0000_ps5_verified + missions_and_tasks.tsv"),
    _sm(2, "Treasure Hunter - Rivals", "csc_trh_rival", "0x8286bde8", "strangers_and_freaks", "Kenton", "Chapter 3", "Jason Only",
        False, None, "Strangers & Freaks / Trophy", "This Was No Boat Accident", "SARC0000_ps5_verified + missions_and_tasks.tsv"),

    # --- Alvan West (Gellhorn's Missing Tourists Strand, Chapters 2-3) ---
    _sm(1, "Gellhorn's Missing Tourists", "css_missing_tourists", "0xf717bd3e", "strangers_and_freaks", "Alvan", "Chapter 2", "Either",
        False, None, "Strangers & Freaks / Trophy", "Strangers & Freaks", "community_hashdb_joaat"),
    _sm(2, "Missing Tourists: Poster Lead", "css_misst", "0x277d4187", "strangers_and_freaks", "Alvan", "Chapter 2", "Either",
        False, None, "Strangers & Freaks / Trophy", "Strangers & Freaks", "community_hashdb_joaat"),
    _sm(3, "Missing Tourists: Cove Investigation", "css_miscv", "0x687479fc", "strangers_and_freaks", "Alvan", "Chapter 2", "Either",
        False, None, "Strangers & Freaks / Trophy", "Strangers & Freaks", "community_hashdb_joaat"),
    _sm(4, "Missing Tourists: Jungle Clues", "css_misjv", "0x54578bd7", "strangers_and_freaks", "Alvan", "Chapter 3", "Either",
        False, None, "Strangers & Freaks / Trophy", "Strangers & Freaks", "community_hashdb_joaat"),
    _sm(5, "Missing Tourists: Trophy Room", "css_mistv", "0x6e00d1e5", "strangers_and_freaks", "Alvan", "Chapter 3", "Either",
        False, None, "Strangers & Freaks / Trophy", "Strangers & Freaks", "community_hashdb_joaat"),
    _sm(6, "Missing Tourists: Lummox County Mine Finale", "css_miscl", "0x958c542f", "strangers_and_freaks", "Alvan", "Chapter 3", "Either",
        False, None, "Strangers & Freaks / Trophy", "Strangers & Freaks", "community_hashdb_joaat"),

    # --- Yago Jimenez (Little Cuba Street Racing Strand, Chapter 3) ---
    _sm(1, "Hit 'n' Run VC Street Racing Intro", "csc_srs_intro", "0x71051924", "strangers_and_freaks", "Yago", "Chapter 3", "Jason Only",
        False, None, "Strangers & Freaks / Trophy", "Strangers & Freaks", "community_hashdb_joaat"),
    _sm(2, "See You Again", "csc_srs_meet", "0x1ad63200", "strangers_and_freaks", "Yago", "Chapter 3", "Jason Only",
        False, None, "Strangers & Freaks / Trophy", "Strangers & Freaks", "stat_owners.tsv + missions_and_tasks.tsv"),
    _sm(3, "Bumper to Bumper", "csc_srs_ropes", "0x3d8b5d44", "strangers_and_freaks", "Yago", "Chapter 3", "Jason Only",
        False, None, "Strangers & Freaks / Trophy", "Strangers & Freaks", "SARC0000_ps5_verified + missions_and_tasks.tsv"),
    _sm(4, "Race Against Yago", "csc_srs_race", "0x8a9c04d7", "strangers_and_freaks", "Yago", "Chapter 3", "Jason Only",
        True, "Hourglass time-sensitive race in Chapter 3; expires if ignored or after Chapter 3", "Optional / Missable", "Strangers & Freaks", "community_hashdb_joaat"),
    _sm(5, "Brother to Brother", "csc_srs_bybst", "0x028f9e1c", "strangers_and_freaks", "Yago", "Chapter 3", "Jason Only",
        False, None, "Strangers & Freaks / Trophy", "Strangers & Freaks", "SARC0000_ps5_verified + missions_and_tasks.tsv"),
    _sm(6, "Join a Street Race", "recorded_optional_47dc640a", "0x47dc640a", "crew_and_contact_jobs", "Yago", "Chapter 3", "Either",
        False, None, "100% Checklist", "Earn Cash, Not Kudos", "SARC0000_ps5_verified + missions_and_tasks.tsv"),

    # --- Papa Audacity (AudaCity Stunt Show Strand, Chapters 3-4) ---
    _sm(1, "The Unknown Stuntman (Pitch)", "csc_stu_intro", "0xe6001b17", "strangers_and_freaks", "Papa Audacity", "Chapter 3", "Either",
        False, None, "Strangers & Freaks / Trophy", "Strangers & Freaks", "community_hashdb_joaat"),
    _sm(2, "Trial by Fire (First Stunt)", "csc_stu_fstnt", "0xc8f8c028", "strangers_and_freaks", "Papa Audacity", "Chapter 3", "Either",
        False, None, "Strangers & Freaks / Trophy", "Strangers & Freaks", "community_hashdb_joaat"),
    _sm(3, "AudaCity Directed Stunt 06", "csc_stu_stn06", "0x07acfa38", "strangers_and_freaks", "Papa Audacity", "Chapter 3", "Either",
        False, None, "Strangers & Freaks / Trophy", "Strangers & Freaks", "SARC0000_ps5_verified + community_hashdb_joaat"),
    _sm(4, "AudaCity Directed Stunt 08", "csc_stu_stn08", "0xdaf120c1", "strangers_and_freaks", "Papa Audacity", "Chapter 3", "Either",
        False, None, "Strangers & Freaks / Trophy", "Strangers & Freaks", "SARC0000_ps5_verified + community_hashdb_joaat"),
    _sm(5, "Quit Your Job, Sell Your House", "csc_stu_stadm", "0x512baeb5", "strangers_and_freaks", "Papa Audacity", "Chapter 4", "Either",
        False, None, "Strangers & Freaks / Trophy", "Strangers & Freaks", "stat_owners.tsv + missions_and_tasks.tsv"),
    _sm(6, "Catching a Whale", "csc_stu_plane", "0x612225c1", "strangers_and_freaks", "Papa Audacity", "Chapter 4", "Either",
        False, None, "Strangers & Freaks / Trophy", "Strangers & Freaks", "SARC0000_ps5_verified + missions_and_tasks.tsv"),
    _sm(7, "The AudaCity (Launch Party)", "csc_stu_party", "0x45a85dea", "strangers_and_freaks", "Papa Audacity", "Chapter 4", "Either",
        False, None, "Strangers & Freaks / Trophy", "Strangers & Freaks", "SARC0000_ps5_verified + missions_and_tasks.tsv"),

    # --- Yvonne (Dodos Rising Strand, Chapters 3-4) ---
    _sm(1, "Bring Out the Chimp", "csc_eco_monk", "0xc14e510a", "strangers_and_freaks", "Yvonne (Dodos Rising)", "Chapter 3", "Either",
        False, None, "Strangers & Freaks / Trophy", "Strangers & Freaks", "stat_owners.tsv + missions_and_tasks.tsv"),
    _sm(2, "Sisters of the Sea", "csc_eco_whale", "0xdfdfe85f", "strangers_and_freaks", "Yvonne (Dodos Rising)", "Chapter 3", "Either",
        False, None, "Strangers & Freaks / Trophy", "Strangers & Freaks", "stat_owners.tsv + missions_and_tasks.tsv"),
    _sm(3, "Twin Flames", "csc_eco_frack", "0x143ade4f", "strangers_and_freaks", "Yvonne (Dodos Rising)", "Chapter 4", "Either",
        False, None, "Strangers & Freaks / Trophy", "Strangers & Freaks", "stat_owners.tsv + missions_and_tasks.tsv"),
    _sm(4, "Dodo, Rise!", "csc_eco_finale", "0x42c1fe07", "strangers_and_freaks", "Yvonne (Dodos Rising)", "Chapter 4", "Either",
        False, None, "Strangers & Freaks / Trophy", "Strangers & Freaks", "stat_owners.tsv + missions_and_tasks.tsv"),

    # --- Andy (Cellerica Strand, Chapters 3-4) ---
    _sm(1, "PEACH!", "csc_mlm_initi", "0xd06a1205", "strangers_and_freaks", "Andy", "Chapter 3", "Lucia Only",
        False, None, "Strangers & Freaks / Trophy", "Road to Rehabilitation", "SARC0000_ps5_verified + missions_and_tasks.tsv"),
    _sm(2, "Read the Label", "csc_mlm_ledr2", "0xcef46b49", "strangers_and_freaks", "Andy", "Chapter 3", "Lucia Only",
        False, None, "Strangers & Freaks / Trophy", "Road to Rehabilitation", "SARC0000_ps5_verified + community_hashdb_joaat"),
    _sm(3, "Climbing the Cellerichain (Part 1)", "csc_mlm_dlvr1", "0x5f4ae7b9", "strangers_and_freaks", "Andy", "Chapter 3", "Lucia Only",
        False, None, "Strangers & Freaks / Trophy", "Road to Rehabilitation", "stat_owners.tsv + missions_and_tasks.tsv"),
    _sm(4, "Climbing the Cellerichain (Part 2)", "csc_mlm_dlvr2", "0x4d084334", "strangers_and_freaks", "Andy", "Chapter 3", "Lucia Only",
        False, None, "Strangers & Freaks / Trophy", "Road to Rehabilitation", "missions_and_tasks.tsv + community_hashdb_joaat"),
    _sm(5, "Climbing the Cellerichain (Part 3)", "csc_mlm_dlvr3", "0x0018a952", "strangers_and_freaks", "Andy", "Chapter 3", "Lucia Only",
        False, None, "Strangers & Freaks / Trophy", "Road to Rehabilitation", "missions_and_tasks.tsv + community_hashdb_joaat"),
    _sm(6, "Climbing the Cellerichain (Strand Completion)", "recorded_optional_900bf652", "0x900bf652", "strangers_and_freaks", "Andy", "Chapter 3", "Lucia Only",
        False, None, "100% Checklist", "Road to Rehabilitation", "SARC0000_ps5_verified + tasks.py"),
    _sm(7, "Puff Puff Pass", "csc_mlm_wrhs", "0xb16a68e5", "strangers_and_freaks", "Andy", "Chapter 4", "Lucia Only",
        False, None, "Strangers & Freaks / Trophy", "Road to Rehabilitation", "SARC0000_ps5_verified + missions_and_tasks.tsv"),

    # --- Dr. Merle (No Flushers Strand, Chapters 3-4) ---
    _sm(1, "No Flushers: Sky Message Clue", "css_skymc", "0x452bfd44", "strangers_and_freaks", "Dr. Merle", "Chapter 3", "Either",
        False, None, "Strangers & Freaks / Trophy", "Strangers & Freaks", "community_hashdb_joaat"),
    _sm(2, "The Final Flush", "css_skymr", "0xd4f31cf4", "strangers_and_freaks", "Dr. Merle", "Chapter 4", "Either",
        False, None, "Strangers & Freaks / Trophy", "Strangers & Freaks", "stat_owners.tsv + missions_and_tasks.tsv"),

    # --- Freddie (Survival Compound Strand, Chapters 3-4) ---
    _sm(1, "Survival Compound: Introduction", "css_survival_compound", "0x80d37052", "strangers_and_freaks", "Freddie", "Chapter 3", "Either",
        False, None, "Strangers & Freaks / Trophy", "Strangers & Freaks", "community_hashdb_joaat"),
    _sm(2, "Survival Compound: Compound Trap", "css_surctr", "0x2ea58211", "strangers_and_freaks", "Freddie", "Chapter 3", "Either",
        False, None, "Strangers & Freaks / Trophy", "Strangers & Freaks", "community_hashdb_joaat"),
    _sm(3, "Survival Compound: Bunker Raid", "css_surcrd", "0x50954898", "strangers_and_freaks", "Freddie", "Chapter 4", "Either",
        False, None, "Strangers & Freaks / Trophy", "Strangers & Freaks", "community_hashdb_joaat"),

    # --- Rogue Deputy Strand (Chapters 2-4) ---
    _sm(1, "Rogue Deputy: Drummer", "css_rmbdp", "0xdbc48ec3", "strangers_and_freaks", "Rogue Deputy", "Chapter 2", "Either",
        False, None, "Strangers & Freaks / Trophy", "Strangers & Freaks", "community_hashdb_joaat"),
    _sm(2, "Rogue Deputy: Street Performer", "css_rmdpsp", "0x1e65810a", "strangers_and_freaks", "Rogue Deputy", "Chapter 3", "Either",
        False, None, "Strangers & Freaks / Trophy", "Strangers & Freaks", "community_hashdb_joaat"),
    _sm(3, "Rogue Deputy: Emergent Confrontation", "css_rmdpec", "0x6f0bfac6", "strangers_and_freaks", "Rogue Deputy", "Chapter 3", "Either",
        False, None, "Strangers & Freaks / Trophy", "Strangers & Freaks", "community_hashdb_joaat"),
    _sm(4, "Rogue Deputy: Kidnapping Finale", "css_rmdppk", "0xc66e8b4e", "strangers_and_freaks", "Rogue Deputy", "Chapter 4", "Either",
        False, None, "Strangers & Freaks / Trophy", "Strangers & Freaks", "community_hashdb_joaat"),

    # --- UFO Seeker Strand (Chapters 3-4) ---
    _sm(1, "UFO Abduction: Escape", "css_ufoaes", "0xccdd0c0a", "strangers_and_freaks", "UFO Seeker", "Chapter 3", "Either",
        False, None, "Strangers & Freaks / Trophy", "The Truth Is Out There", "community_hashdb_joaat"),
    _sm(2, "UFO Abduction: Retrieve Alien", "css_ufoara", "0xc9b60901", "strangers_and_freaks", "UFO Seeker", "Chapter 4", "Either",
        False, None, "Strangers & Freaks / Trophy", "The Truth Is Out There", "SARC0000_ps5_verified + community_hashdb_joaat"),

    # --- Pilot Pete (The Last Mile Smuggling Strand, Chapter 4) ---
    _sm(1, "The Last Mile: Passing the Torch", "com_smglr_rp", "0x4ac3eb03", "crew_and_contact_jobs", "Pilot Pete", "Chapter 4", "Jason Only",
        False, None, "Strangers & Freaks / Trophy", "Strangers & Freaks", "SARC0000_ps5_verified + missions_and_tasks.tsv"),
    _sm(2, "The Last Mile: Stormy Weather", "recorded_optional_8d14cfe4", "0x8d14cfe4", "crew_and_contact_jobs", "Pilot Pete", "Chapter 4", "Jason Only",
        False, None, "Strangers & Freaks / Trophy", "Strangers & Freaks", "SARC0000_ps5_verified + missions_and_tasks.tsv"),
    _sm(3, "The Last Mile: Hostile Takeover", "recorded_optional_ee5fe964", "0xee5fe964", "crew_and_contact_jobs", "Pilot Pete", "Chapter 4", "Jason Only",
        False, None, "Strangers & Freaks / Trophy", "Strangers & Freaks", "SARC0000_ps5_verified + missions_and_tasks.tsv"),
    _sm(4, "The Last Mile: Over and Out", "recorded_optional_74ed2fe5", "0x74ed2fe5", "crew_and_contact_jobs", "Pilot Pete", "Chapter 4", "Jason Only",
        False, None, "Strangers & Freaks / Trophy", "Strangers & Freaks", "SARC0000_ps5_verified + missions_and_tasks.tsv"),
    _sm(5, "The Last Mile: Smuggler Delivery", "com_smglr_del", "0x62d61024", "crew_and_contact_jobs", "Pilot Pete", "Chapter 4", "Jason Only",
        False, None, "100% Checklist", "Strangers & Freaks", "community_hashdb_joaat"),

    # --- Randy (Showroom / Wish List Strand, Chapters 3-4) ---
    _sm(1, "¡Dale Mamba!", "cti_show_links", "0xe3d0f7e5", "crew_and_contact_jobs", "Randy", "Chapter 3", "Either",
        False, None, "100% Checklist", "Supply & Demand", "SARC0000_ps5_verified + community_hashdb_joaat"),
    _sm(2, "Mansion Thrax", "com_show_ferry", "0xe8e69f02", "crew_and_contact_jobs", "Randy", "Chapter 3", "Either",
        False, None, "100% Checklist", "Supply & Demand", "SARC0000_ps5_verified + missions_and_tasks.tsv"),
    _sm(3, "Delivery Day", "com_show_trailer", "0x69804b7d", "crew_and_contact_jobs", "Randy", "Chapter 4", "Either",
        False, None, "100% Checklist", "Supply & Demand", "SARC0000_ps5_verified + missions_and_tasks.tsv", completion_type=3),

    # --- Tyrone (Kitty Litter / Synthetic Labs Strand, Chapter 3) ---
    _sm(1, "Spin on This", "com_dlr_cook", "0x11609837", "crew_and_contact_jobs", "Tyrone", "Chapter 3", "Jason Only",
        False, None, "100% Checklist", "Spin On This!", "SARC0000_ps5_verified + missions_and_tasks.tsv", completion_type=3),

    # --- Yasmani (Robbery, Vault, Jewelry & Payday Tips, Chapters 3-4) ---
    _sm(1, "That's Where The Money Is...", "cti_cbn_vault", "0x56fa677a", "yasmani_robbery_tips", "Yasmani", "Chapter 3", "Either",
        False, None, "100% Checklist", "Maximum Withdrawal", "SARC0000_ps5_verified + community_hashdb_joaat"),
    _sm(2, "Yasmani: Bank Job Tip", "com_cbn_bnkgb", "0x9c40a247", "yasmani_robbery_tips", "Yasmani", "Chapter 3", "Either",
        False, None, "100% Checklist", None, "community_hashdb_joaat"),
    _sm(3, "Yasmani Tip: ShoreFront Downtown", "cti_cbn_bank_sfdt", "0xdbef0161", "yasmani_robbery_tips", "Yasmani", "Chapter 3", "Either",
        False, None, "100% Checklist", None, "community_hashdb_joaat"),
    _sm(4, "Yasmani Tip: ShoreFront HQ", "cti_cbn_bank_sfhq", "0xc0db693a", "yasmani_robbery_tips", "Yasmani", "Chapter 3", "Either",
        False, None, "100% Checklist", None, "community_hashdb_joaat"),
    _sm(5, "Yasmani Tip: ShoreFront Ocean Beach", "cti_cbn_bank_sfob", "0xb98dd9d3", "yasmani_robbery_tips", "Yasmani", "Chapter 3", "Either",
        False, None, "100% Checklist", None, "community_hashdb_joaat"),
    _sm(6, "Yasmani Tip: Jewelry Store (Decor)", "cti_cbn_js_dec", "0x96a1db7a", "yasmani_robbery_tips", "Yasmani", "Chapter 3", "Either",
        False, None, "100% Checklist", None, "community_hashdb_joaat"),
    _sm(7, "Yasmani Tip: Jewelry Store (Rockridge)", "cti_cbn_js_rock", "0xe362c837", "yasmani_robbery_tips", "Yasmani", "Chapter 3", "Either",
        False, None, "100% Checklist", None, "community_hashdb_joaat"),
    _sm(8, "Yasmani Tip: Jewelry Store (Shore)", "cti_cbn_js_shr", "0xcc3cd395", "yasmani_robbery_tips", "Yasmani", "Chapter 3", "Either",
        False, None, "100% Checklist", None, "community_hashdb_joaat"),
    _sm(9, "Yasmani Tip: Jewelry Store (Waning Sands)", "cti_cbn_js_wan", "0x7efae630", "yasmani_robbery_tips", "Yasmani", "Chapter 3", "Either",
        False, None, "100% Checklist", None, "community_hashdb_joaat"),
    _sm(10, "Yasmani Tip: Payday Loans (Rockridge)", "cti_cbn_pay_rock", "0x2efceea2", "yasmani_robbery_tips", "Yasmani", "Chapter 3", "Either",
        False, None, "100% Checklist", None, "community_hashdb_joaat"),
    _sm(11, "Yasmani Tip: Payday Loans (Southside)", "cti_cbn_pay_sths", "0xaa064e57", "yasmani_robbery_tips", "Yasmani", "Chapter 3", "Either",
        False, None, "100% Checklist", None, "community_hashdb_joaat"),

    # --- Shirley (Chapter 1 Neighbor Favors — Strictly Missable) ---
    _sm(1, "Get Shirley's Rum", "ft_bbncru", "0x0eb9c7e8", "errands_and_favors", "Shirley", "Chapter 1", "Jason Only",
        True, "Missable: permanently expires upon starting Chapter 1 mission Tourist Trap", "Optional / Missable", None, "community_hashdb_joaat"),
    _sm(2, "Steal the Scooter", "ft_bbncsc", "0xc1eead1f", "errands_and_favors", "Shirley", "Chapter 1", "Jason Only",
        True, "Missable: permanently expires upon starting Chapter 1 mission Tourist Trap", "Optional / Missable", None, "community_hashdb_joaat"),
    _sm(3, "Shirley's Shopping Favor", "ft_kbbns", "0x4e981ffc", "errands_and_favors", "Shirley", "Chapter 1", "Jason Only",
        True, "Missable: Chapter 1 Key Lento neighbor favor", "Optional / Missable", None, "community_hashdb_joaat"),

    # --- Cal (Chapter 1 Hangouts & Fishing) ---
    _sm(1, "Ring the Bell!", "up_fridrink", "0x451ffbbf", "errands_and_favors", "Cal", "Chapter 1", "Jason Only",
        True, "Missable: must be completed before Chapter 1 mission Swamped", "Optional / Missable", None, "community_hashdb_joaat"),
    _sm(2, "Cal's Fishing Challenge", "ie_htfsh", "0x7642d722", "errands_and_favors", "Cal", "Chapter 1", "Jason Only",
        False, None, "Strangers & Freaks / Trophy", "Baited My Tackle", "community_hashdb_joaat"),
    _sm(3, "Shoot Hoops with Cal", "up_cal_basketball", "0x9c32021d", "errands_and_favors", "Cal", "Chapter 1", "Jason Only",
        True, "Missable: Chapter 1 hangout before leaving the Keys", "Optional / Missable", None, "community_hashdb_joaat"),

    # --- Shayna (Chapter 4 Time-Sensitive Prison Pickup) ---
    _sm(1, "This is a Free Call From...", "ie_pracq", "0x8321a1b0", "errands_and_favors", "Shayna", "Chapter 4", "Lucia Only",
        True, "Hourglass time-sensitive pickup in Chapter 4 after Lawyer Up; expires before Sunset", "Optional / Missable", None, "community_hashdb_joaat"),

    # --- Felipe (Chapter 4 Conditional / Time-Sensitive Heist Aftermath) ---
    _sm(1, "Bad Driver!", "com_rob_kill", "0x0aabbf63", "crew_and_contact_jobs", "Felipe", "Chapter 4", "Either",
        True, "Missable: unlocks after Party Hard and expires upon starting Power Play", "Optional / Missable", None, "SARC0009_ps5_verified + missions_and_tasks.tsv"),
    _sm(2, "Collect Felipe's Gift", "recorded_optional_4d41c9ff", "0x4d41c9ff", "crew_and_contact_jobs", "Felipe", "Chapter 4", "Either",
        True, "Conditional follow-up if Felipe is spared in Bad Driver!", "Optional / Missable", None, "SARC0009_ps5_verified + missions_and_tasks.tsv"),

    # --- Donnie (Chapter 1 Smuggling Aftermath) ---
    _sm(1, "Recover Stashed Cocaine", "aft_kbos_plndate", "0xb2ad7e36", "crew_and_contact_jobs", "Donnie", "Chapter 1", "Jason Only",
        True, "Chapter 1 aftermath task after Down to Earth; cutoff before Swamped", "100% Checklist", None, "SARC0000_ps5_verified + community_hashdb_joaat"),
    _sm(2, "Find the Lost Drugs", "recorded_optional_79e44764", "0x79e44764", "crew_and_contact_jobs", "Donnie", "Chapter 1", "Jason Only",
        True, "Chapter 1 Key Lento contraband recovery", "100% Checklist", None, "SARC0000_ps5_verified + missions_and_tasks.tsv"),

    # --- Jason & Lucia (Welcome-Back Errands, Partner Hangouts & Safehouse Tasks) ---
    _sm(1, "Pick Up Groceries", "ft_keys_groceries", "0x30d513e9", "errands_and_favors", "Jason & Lucia", "Chapter 1", "Jason Only",
        True, "Missable: Chapter 1 welcome-back prep before Coming Home", "Optional / Missable", None, "SARC0000_ps5_verified + community_hashdb_joaat"),
    _sm(2, "Flowers For a Lady", "ft_pgift", "0xf51ef13e", "errands_and_favors", "Jason & Lucia", "Chapter 1", "Jason Only",
        True, "Missable: Chapter 1 welcome-back prep before Coming Home", "Optional / Missable", None, "SARC0000_ps5_verified + community_hashdb_joaat"),
    _sm(3, "Keepsake", "ft_pjewel", "0x64957eea", "errands_and_favors", "Jason & Lucia", "Chapter 1", "Jason Only",
        True, "Missable: Chapter 1 welcome-back prep before Coming Home", "Optional / Missable", None, "SARC0000_ps5_verified + community_hashdb_joaat"),
    _sm(4, "Get the Chop", "ft_jhair", "0x55224cae", "errands_and_favors", "Jason & Lucia", "Chapter 1", "Jason Only",
        True, "Missable: Chapter 1 welcome-back haircut before Coming Home", "Optional / Missable", None, "SARC0000_ps5_verified + community_hashdb_joaat"),
    _sm(5, "New Look", "ft_lhair", "0x635cc097", "errands_and_favors", "Jason & Lucia", "Chapter 1", "Lucia Only",
        False, None, "Optional / Missable", None, "community_hashdb_joaat + Discovery_ps5_verified"),
    _sm(6, "Go Home and Sleep", "recorded_optional_dd3cb651", "0xdd3cb651", "errands_and_favors", "Jason & Lucia", "Chapter 1", "Solo Only",
        True, "Missable: early Chapter 1 safehouse rest task", "Optional / Missable", None, "SARC0009_ps5_verified + missions_and_tasks.tsv"),
    _sm(7, "If the Clothes Fit", "com_oldf_clot", "0xe77dd015", "errands_and_favors", "Jason & Lucia", "Chapter 2", "Lucia Only",
        True, "Missable: Chapter 2 errand for Lucia", "Optional / Missable", None, "SARC0000_ps5_verified + community_hashdb_joaat"),
    _sm(8, "Explore Capri Together", "recorded_optional_8cfa0575", "0x8cfa0575", "errands_and_favors", "Jason & Lucia", "Chapter 2", "Either",
        True, "Missable: Chapter 2 partner outing in Capri", "Optional / Missable", None, "SARC0000_ps5_verified + missions_and_tasks.tsv"),
    _sm(9, "Hotel Poolside Hangout", "ho_par_holpo", "0xb7c4c9dc", "errands_and_favors", "Jason & Lucia", "Chapter 3", "Either",
        False, None, "Optional / Missable", None, "community_hashdb_joaat"),
    _sm(10, "Partner Tattoo Hangout", "ho_par_tattoo", "0xb7e035f6", "errands_and_favors", "Jason & Lucia", "Chapter 3", "Either",
        False, None, "Optional / Missable", None, "community_hashdb_joaat"),

    # --- Dre'Quan & Random Encounter Highlights ---
    _sm(1, "Dre'Quan's Gift", "recorded_optional_5dcd3cd3", "0x5dcd3cd3", "crew_and_contact_jobs", "Dre'Quan", "Chapter 4", "Either",
        False, None, "100% Checklist", None, "SARC0000_ps5_verified + missions_and_tasks.tsv"),
    _sm(2, "No Paws Clause", "ie_polcc", "0x4e808b50", "random_encounters", "Chase", "Chapter 3", "Either",
        True, "Missable: permanently lost if Vice City police kill Chase during the night encounter on Miramar Drive", "Optional / Missable", None, "socialposts.py + community_hashdb_joaat"),
]

assert len(OPTIONAL_99) == 99, f"Expected exactly 99 optional side missions, got {len(OPTIONAL_99)}"
assert len({x["hash"] for x in OPTIONAL_99}) == 99, "Duplicate hashes in OPTIONAL_99!"


# Sub-tasks: Tyrone's 20 Synthetic Labs, Moses' 6 Mechanic Vehicle Tips, BuckMe Save for the Future (4),
# Vehicle Gifts & Extra Favors (all verified unique 32-bit joaat hashes!)
SYNTHETIC_LABS = [
    ("syntheticslabbalserotrailer", "Synthetic Lab: Balsero Trailer"),
    ("syntheticslabcentralcrosstownlockup", "Synthetic Lab: Central Crosstown Lockup"),
    ("syntheticslabcentralrockridgelockup", "Synthetic Lab: Central Rockridge Lockup"),
    ("syntheticslabcrosstowncondo", "Synthetic Lab: Crosstown Condo"),
    ("syntheticslabdecorlockup", "Synthetic Lab: Decor Lockup"),
    ("syntheticslabeastlaperletrailer", "Synthetic Lab: East La Perle Trailer"),
    ("syntheticslabeastrockridgecondo", "Synthetic Lab: East Rockridge Condo"),
    ("syntheticslablittlecubacondo", "Synthetic Lab: Little Cuba Condo"),
    ("syntheticslabnorthbalserolockup", "Synthetic Lab: North Balsero Lockup"),
    ("syntheticslabnorthcrosstowncondo", "Synthetic Lab: North Crosstown Condo"),
    ("syntheticslabnorthcrosstownlockup", "Synthetic Lab: North Crosstown Lockup"),
    ("syntheticslabrockridgecondo", "Synthetic Lab: Rockridge Condo"),
    ("syntheticslabrockridgelockup", "Synthetic Lab: Rockridge Lockup"),
    ("syntheticslabsaltoncondo", "Synthetic Lab: Salton Condo"),
    ("syntheticslabsaltonlockup", "Synthetic Lab: Salton Lockup"),
    ("syntheticslabsouthbalserolockup", "Synthetic Lab: South Balsero Lockup"),
    ("syntheticslabtequestacondo", "Synthetic Lab: Tequesta Condo"),
    ("syntheticslabvicecitylockup", "Synthetic Lab: Vice City Lockup"),
    ("syntheticslabvicedaletrailer", "Synthetic Lab: Vice-Dale Trailer"),
    ("syntheticslabwestlaperletrailer", "Synthetic Lab: West La Perle Trailer"),
]

MECHANIC_TIPS = [
    ("mechanicvehicletipbarkingdog", "Moses Vehicle Tip: Barking Dog"),
    ("mechanicvehicletipclubhouse", "Moses Vehicle Tip: Clubhouse"),
    ("mechanicvehicletipgoodguy", "Moses Vehicle Tip: Good Guy"),
    ("mechanicvehicletiphousegarage", "Moses Vehicle Tip: House Garage"),
    ("mechanicvehicletipstoragelockups", "Moses Vehicle Tip: Storage Lockups"),
    ("mechanicvehicletipswamprace", "Moses Vehicle Tip: Swamp Race"),
]

EXTRA_NAMED_SUBTASKS = [
    ("recorded_optional_1bb53970", "0x1bb53970", "Save for the Future (Tier 1)", "BuckMe", "Chapter 1", "Either", False, "100% Checklist"),
    ("recorded_optional_9d73bcef", "0x9d73bcef", "Save for the Future (Tier 2)", "BuckMe", "Chapter 2", "Either", False, "100% Checklist"),
    ("recorded_optional_e9ced5a4", "0xe9ced5a4", "Save for the Future (Tier 3)", "BuckMe", "Chapter 3", "Either", False, "100% Checklist"),
    ("recorded_optional_f618ee38", "0xf618ee38", "Save for the Future (Tier 4)", "BuckMe", "Chapter 4", "Either", False, "100% Checklist"),
    ("ft_se_garage", "0x2590efe8", "Collect your Dominator Buggy", "Bonus / Garage", "Chapter 1", "Either", False, "100% Checklist"),
    ("ft_gta_plus_garage", "0x8c9379f4", "Collect your Venturas BLVD Elegy", "Bonus / Garage", "Chapter 1", "Either", False, "100% Checklist"),
    ("recorded_optional_2007429b", "0x2007429b", "Collect your '55 Vapid Stanier", "Bonus / Garage", "Chapter 1", "Either", False, "100% Checklist"),
    ("ft_ganado", "0x50f6730a", "Collect the Ganado", "Donnie", "Chapter 1", "Jason Only", True, "Optional / Missable"),
    ("ft_motel_painks", "0x30515948", "Get Motel Painkillers", "Jason & Lucia", "Chapter 2", "Either", True, "Optional / Missable"),
    ("ft_mtl_gun", "0x3b9248ee", "Motel Gun Errand", "Jason & Lucia", "Chapter 2", "Either", True, "Optional / Missable"),
    ("ft_amuco_second_interaction", "0xab5b5242", "Gear Up (Second Visit)", "Jason & Lucia", "Chapter 1", "Jason Only", False, "100% Checklist"),
    ("ho_par_cfrwk", "0x521e7862", "Collect Partner from Work", "Jason & Lucia", "Chapter 2", "Either", False, "Optional / Missable"),
    ("ho_par_dtowk", "0xd3adb0c0", "Drive Partner to Work", "Jason & Lucia", "Chapter 2", "Either", False, "Optional / Missable"),
    ("ft_lcloth", "0xbbccbfe6", "Lucia Clothing Errand", "Jason & Lucia", "Chapter 1", "Lucia Only", False, "Optional / Missable"),
    ("ft_lgncl", "0xe10ba555", "Lucia Gun / Clothing Prep", "Jason & Lucia", "Chapter 1", "Lucia Only", False, "Optional / Missable"),
    ("ft_mlmpr", "0x4549f2c0", "Cellerica Flyer / Intro Prep", "Andy", "Chapter 3", "Lucia Only", False, "Optional / Missable"),
]

# Ambient objectives verified in PS5 saves (ScriptAmbientObjective 0x86572177)
NAMED_AMBIENT_OBJECTIVES = [
    ("smugglerrecoverplane", "Pilot Pete: Recover Smuggler Plane", "Pilot Pete", "Chapter 4", "Jason Only"),
    ("cubanvaultrobbery", "Yasmani: Cuban Vault Robbery", "Yasmani", "Chapter 3", "Either"),
    ("cubanbankrobberyshorefrontoceanbeach", "Yasmani: ShoreFront Ocean Beach Bank", "Yasmani", "Chapter 3", "Either"),
    ("showroomferrycarsteal", "Randy: Ferry Car Steal", "Randy", "Chapter 3", "Either"),
    ("dealersyntheticscook", "Tyrone: Synthetics Cook", "Tyrone", "Chapter 3", "Jason Only"),
    ("motelrecoverrent", "Motel: Recover Rent", "Jason & Lucia", "Chapter 2", "Either"),
    ("motelhaircut", "Motel: Haircut Errand", "Jason & Lucia", "Chapter 2", "Either"),
    ("partnercapri", "Partner Outing: Capri", "Jason & Lucia", "Chapter 2", "Either"),
    ("mechanicintro", "Moses: Mechanic Introduction", "Moses", "Chapter 2", "Either"),
    ("bankheistsetuppolicedistraction", "Bank Heist Prep: Police Distraction", "Crew", "Chapter 3", "Either"),
]

# Additional verified PS5 SARC0000 CompletionType == 2 optional hashes not yet cracked to text strings
PS5_RECORDED_OPTIONAL_EXTRA = (
    0x03e164e7, 0x07d1d866, 0x098d243f, 0x0ad0eaab, 0x0d1f3bb2, 0x0eefd7ab, 0x1138ca67, 0x174e9b2c,
    0x19a16c3e, 0x1a132d06, 0x1a82f38d, 0x1b32e06f, 0x1c4349ab, 0x1e386bf3, 0x1e7cf2cd, 0x1e92251a,
    0x209c39e5, 0x21069d86, 0x217ef147, 0x289fcf0e, 0x290e33a6, 0x2a08cd77, 0x2e0fed44, 0x2e5ff1f3,
    0x31263507, 0x33049e46, 0x381a4ecf, 0x3b109e57, 0x3d64d46a, 0x44531107, 0x449725be, 0x46951099,
    0x480b310b, 0x4929db58, 0x4af76bca, 0x4c7df6fd, 0x4ff06eed, 0x50c7efbc, 0x52c636b8, 0x5388ced9,
    0x5683b21c, 0x57079dae, 0x570aea4d, 0x57b4d816, 0x5a2b9258, 0x5b0fb82f, 0x5bcc93ee, 0x5c964afd,
    0x5cfad5eb, 0x5e11feed, 0x5e14f15d, 0x60a1ba5e, 0x610ac10e, 0x63fbdba0, 0x64048fc1, 0x64715a0e,
    0x64c2deb8, 0x65531245, 0x6599a934, 0x666760c3, 0x6c1c74f9, 0x6f54bf34, 0x72acea45, 0x7304820e,
    0x73179d99, 0x7491d8e1, 0x779dd79b, 0x78221f81, 0x78acbaf5, 0x78bbbfa1, 0x795a52f3, 0x7ad3b9c8,
    0x822e57a2, 0x83598d66, 0x86e4d4e8, 0x873335fd, 0x88632bb4, 0x8913a1db, 0x897e7590, 0x8b8f432d,
    0x8bc5133b, 0x8d124c2a, 0x8d988d0c, 0x8da04fdf, 0x8eac8c4d, 0x8ee40b3d, 0x8f059c6c, 0x916b0d74,
    0x91c2cad4, 0x92cecf8d, 0x95463fc5, 0x96765f4b, 0x98e8a73a, 0x9ddb9029, 0xa21f22b2, 0xa486f097,
    0xa9bedeed, 0xab1b9db3, 0xabd9a24f, 0xac68011a, 0xad8c8a22, 0xae396d9d, 0xaeea021d, 0xb032b1ad,
    0xb341c48b, 0xb71da82f, 0xb8ac868a, 0xc1805a52, 0xc313872d, 0xc638c4cf, 0xc6a4785b, 0xc947d8fb,
    0xcaa30a1e, 0xcbc12cb3, 0xcc05398b, 0xd271b609, 0xd313bfa1, 0xd5836920, 0xd6b633ab, 0xd6fcdb62,
    0xd96bef2a, 0xda9123e7, 0xdfa27b73, 0xe01768b1, 0xe2665bed, 0xe295b9c3, 0xe33d3464, 0xe344a48c,
    0xe4ef6e2f, 0xe80be548, 0xebc96712, 0xec6ad8fd, 0xed1441f7, 0xf02a3848, 0xf0399f7a, 0xf10c61e4,
    0xf2045e41, 0xf77b801c, 0xf7806a93, 0xfc713ce7, 0xfe519aab, 0xff4b8007, 0xff9d7107, 0xffc7f852,
)


def load_tsv(path):
    rows = []
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        hdr = f.readline().rstrip("\r\n").split("\t")
        for line in f:
            parts = line.rstrip("\r\n").split("\t")
            rows.append(dict(zip(hdr, parts + [""] * max(0, len(hdr) - len(parts)))))
    return rows


def build_manifest(hashdb: Path):
    used_comp_hashes = {int(x["hash"], 16) for x in OPTIONAL_99}

    # Build sub-tasks & recorded optional tasks (unique hashes only!)
    sub_tasks = []
    for idx, (key, title) in enumerate(SYNTHETIC_LABS, 1):
        hv = fl.joaat(key)
        assert hv not in used_comp_hashes and hv not in STORY_ONLY_EXCLUSIONS
        used_comp_hashes.add(hv)
        sub_tasks.append({
            "stage_order": idx,
            "title": title,
            "internal_key": key,
            "hash": f"0x{hv:08x}",
            "category": "synthetic_labs",
            "giver": "Tyrone",
            "chapter": "Chapters 3-5",
            "protagonist": "Either",
            "time_sensitive": False,
            "missable_note": None,
            "requirement_type": "100% Checklist",
            "trophy": "Spin On This!",
            "save_target": "ScriptGameCompletion+ScriptAmbientObjective",
            "completion_type": 2,
            "source": "SARC0000_ps5_verified + community_hashdb_joaat",
        })

    for idx, (key, title) in enumerate(MECHANIC_TIPS, 1):
        hv = fl.joaat(key)
        assert hv not in used_comp_hashes and hv not in STORY_ONLY_EXCLUSIONS
        used_comp_hashes.add(hv)
        sub_tasks.append({
            "stage_order": idx,
            "title": title,
            "internal_key": key,
            "hash": f"0x{hv:08x}",
            "category": "mechanic_vehicle_tips",
            "giver": "Moses",
            "chapter": "Chapters 2-5",
            "protagonist": "Either",
            "time_sensitive": False,
            "missable_note": None,
            "requirement_type": "100% Checklist",
            "trophy": None,
            "save_target": "ScriptGameCompletion+ScriptAmbientObjective",
            "completion_type": 2,
            "source": "SARC0000_ps5_verified + community_hashdb_joaat",
        })

    for idx, (key, hhex, title, giver, ch, protag, tsens, rtype) in enumerate(EXTRA_NAMED_SUBTASKS, 1):
        hv = int(hhex, 16)
        if not key.startswith("recorded_optional_"):
            assert fl.joaat(key) == hv, f"joaat mismatch for {key}"
        assert hv not in used_comp_hashes and hv not in STORY_ONLY_EXCLUSIONS
        used_comp_hashes.add(hv)
        sub_tasks.append({
            "stage_order": idx,
            "title": title,
            "internal_key": key,
            "hash": f"0x{hv:08x}",
            "category": "errands_and_favors",
            "giver": giver,
            "chapter": ch,
            "protagonist": protag,
            "time_sensitive": tsens,
            "missable_note": "Chapter-specific optional task" if tsens else None,
            "requirement_type": rtype,
            "trophy": None,
            "save_target": "ScriptGameCompletion",
            "completion_type": 2,
            "source": "missions_and_tasks.tsv + community_hashdb_joaat",
        })

    # Pull all remaining optional hashes from missions_and_tasks.tsv + PS5_RECORDED_OPTIONAL_EXTRA
    mt_rows = load_tsv(hashdb / "data" / "save" / "missions_and_tasks.tsv")
    mt_title_by_hash = {}
    mt_optional_hashes = []
    for r in mt_rows:
        if not r.get("content_id"):
            continue
        hv = int(r["content_id"], 16)
        kind = (r.get("kind") or "").lower()
        if "story" == kind.strip():
            continue
        if r.get("title"):
            mt_title_by_hash[hv] = r["title"]
        if hv not in STORY_ONLY_EXCLUSIONS:
            mt_optional_hashes.append(hv)

    rec_idx = 0
    for hv in sorted(set(PS5_RECORDED_OPTIONAL_EXTRA) | set(mt_optional_hashes)):
        if hv in used_comp_hashes or hv in STORY_ONLY_EXCLUSIONS:
            continue
        used_comp_hashes.add(hv)
        rec_idx += 1
        known_t, known_m = tasks.KNOWN_OPTIONAL.get(hv, (None, None))
        title = mt_title_by_hash.get(hv) or known_t or f"Optional World Task 0x{hv:08x}"
        sub_tasks.append({
            "stage_order": rec_idx,
            "title": title,
            "internal_key": known_m or f"recorded_optional_{hv:08x}",
            "hash": f"0x{hv:08x}",
            "category": "recorded_optional_tasks",
            "giver": "World / Optional",
            "chapter": "Chapters 1-5",
            "protagonist": "Either",
            "time_sensitive": False,
            "missable_note": None,
            "requirement_type": "100% Checklist",
            "trophy": None,
            "save_target": "ScriptGameCompletion+ScriptAmbientObjective",
            "completion_type": 3 if hv in DUAL_COMPLETION_IDS else 2,
            "source": "SARC0000_ps5_verified + missions_and_tasks.tsv",
        })

    # Ambient objectives (ScriptAmbientObjective 0x86572177)
    ambient_objectives = []
    for idx, (key, title, giver, ch, protag) in enumerate(NAMED_AMBIENT_OBJECTIVES, 1):
        hv = fl.joaat(key)
        ambient_objectives.append({
            "stage_order": idx,
            "title": title,
            "internal_key": key,
            "hash": f"0x{hv:08x}",
            "category": "ambient_objectives",
            "giver": giver,
            "chapter": ch,
            "protagonist": protag,
            "time_sensitive": False,
            "missable_note": None,
            "requirement_type": "100% Checklist",
            "trophy": None,
            "save_target": "ScriptAmbientObjective",
            "target_state": 3,
            "source": "SARC0000_ps5_verified + community_hashdb_joaat",
        })

    # Races (41 unique race stats rows + 11 ContentPools 1st-place ContentIds + 7 VC Best-Finish ints)
    races = []
    for idx, r in enumerate(activities2.RACES, 1):
        grp = activities2.KNOWN_RACE_GROUP.get(r) or ("vcgroup" if r in activities2.VC_RACES else "series_race")
        giver = "Hit 'n' Run VC" if grp == "vcgroup" else ("Thrillbilly Mud Club" if grp == "thrillbillymudclubgroup" else "Leonida Racing")
        races.append({
            "stage_order": idx,
            "title": f"{giver} Race #{idx:02d} (0x{r:08x})",
            "internal_key": f"race_{r:08x}",
            "hash": f"0x{r:08x}",
            "category": "races",
            "giver": giver,
            "chapter": "Chapters 2-5",
            "protagonist": "Either",
            "time_sensitive": False,
            "missable_note": None,
            "requirement_type": "100% Checklist",
            "trophy": "Earn Cash, Not Kudos",
            "save_target": "Stats+ContentPools+ScriptContentPersistent",
            "target_placement": 1,
            "target_state": "Completed + 1st Place (first=0x6d65fff1)",
            "series_group": grp,
            "source": "activities2.py + stat_qualifiers.tsv",
        })

    race_content_pools = []
    for pool_id, pool_name, pool_label, cids in activities2.RACE_CONTENT:
        for idx, cid in enumerate(cids, 1):
            race_content_pools.append({
                "stage_order": idx,
                "pool_hash": f"0x{pool_id:08x}",
                "pool_name": pool_name,
                "label": pool_label,
                "content_id_u64": cid,
                "required_unlocks": [f"0x{u:08x}" for u in activities2.PLACES],
                "target_placement": 1,
            })

    # Race Challenges (13 -> Gold medal = 4)
    race_challenges = []
    for idx, (cid, lab) in enumerate(activities2.RACE_CHALLENGES, 1):
        hv = fl.h(cid)
        key = cid if isinstance(cid, str) else f"race_challenge_{hv:08x}"
        if hv == 0x5d16f293:
            key = "waningsandsmx"
            lab = lab or "Motocross (Waning Sands)"
        race_challenges.append({
            "stage_order": idx,
            "title": lab or f"Race Challenge #{idx:02d} (0x{hv:08x})",
            "internal_key": key,
            "hash": f"0x{hv:08x}",
            "category": "race_challenges",
            "giver": "Leonida Racing",
            "chapter": "Chapters 2-5",
            "protagonist": "Either",
            "time_sensitive": False,
            "missable_note": None,
            "requirement_type": "100% Checklist",
            "trophy": None,
            "save_target": "Stats",
            "target_medal": activities2.GOLD,
            "target_placement": 1,
            "source": "activities2.py + stat_qualifiers.tsv",
        })

    # Drone Time Trials (14 venues x 3 routes = 42)
    drone_trials = []
    d_idx = 0
    for venue in activities2.DRONE_VENUES:
        for route in activities2.DRONE_ROUTES:
            d_idx += 1
            key = f"drone_{venue}_{route}"
            drone_trials.append({
                "stage_order": d_idx,
                "title": f"Top Fun Drone: {venue.title()} ({route.upper()})",
                "internal_key": key,
                "venue_owner": venue,
                "route_qualifier": route,
                "hash": f"0x{fl.joaat(key):08x}",
                "venue_hash": f"0x{fl.joaat(venue):08x}",
                "route_hash": f"0x{fl.joaat(route):08x}",
                "category": "drone_time_trials",
                "giver": "Top Fun Drones",
                "chapter": "Chapters 2-5",
                "protagonist": "Either",
                "time_sensitive": False,
                "missable_note": None,
                "requirement_type": "100% Checklist",
                "trophy": "Top Fun",
                "save_target": "Stats",
                "target_completionstate": activities2.DRONE_DONE,
                "target_placement": 1,
                "source": "activities2.py + stat_owners.tsv",
            })

    # Shooting Ranges (42 courses -> Gold medal = 4)
    shooting_ranges = []
    sr_idx = 0
    for venue, rng, tiers in activities2.RANGES:
        owner = f"{venue}{rng}range"
        rlabel = activities2.RANGE_LABELS.get(rng, rng)
        for tier in tiers:
            sr_idx += 1
            cid = f"{owner}/{tier}"
            shooting_ranges.append({
                "stage_order": sr_idx,
                "title": f"{venue.title()} — {rlabel} ({tier.title()})",
                "internal_key": cid,
                "hash": f"0x{fl.joaat(cid):08x}",
                "owner_hash": f"0x{fl.joaat(owner):08x}",
                "tier_hash": f"0x{fl.joaat(tier):08x}",
                "category": "shooting_ranges",
                "giver": "Shooting Ranges",
                "chapter": "Chapters 1-5",
                "protagonist": "Either",
                "time_sensitive": False,
                "missable_note": None,
                "requirement_type": "100% Checklist",
                "trophy": "The Shootist",
                "save_target": "Stats",
                "target_medal": activities2.GOLD,
                "source": "activities2.py + stat_owners.tsv",
            })

    # Robberies from robbery_locations.tsv (all 175)
    rob_rows = load_tsv(hashdb / "data" / "save" / "robbery_locations.tsv")
    robberies_list = []
    for idx, r in enumerate(rob_rows, 1):
        hv = int(r["id"], 16)
        rtype = r["type"]
        cat_label = {
            "fleeca": "Bank Job", "lombank": "Bank Job", "shorefront": "Bank Job", "otherbank": "Bank Job",
            "payday": "Payday Loan Job", "jewelry": "Smash 'n' Grab", "pawn": "Smash 'n' Grab",
            "convenience": "Stick Up", "liquor": "Stick Up", "fastfood": "Fast Food (Read-Only)",
        }.get(rtype, rtype.title())
        robberies_list.append({
            "stage_order": idx,
            "title": r["label"],
            "internal_key": r["name"] or f"robbery_{hv:08x}",
            "hash": f"0x{hv:08x}",
            "robbery_type": rtype,
            "robbery_group": cat_label,
            "flags": r["flags"],
            "category": "robberies",
            "giver": "Robberies",
            "chapter": "Chapters 1-5",
            "protagonist": "Either",
            "time_sensitive": False,
            "missable_note": None,
            "requirement_type": "100% Checklist",
            "trophy": "Maximum Withdrawal" if rtype in ("fleeca", "lombank", "shorefront", "otherbank") else None,
            "save_target": "Discovery+Stats",
            "source": "robbery_locations.tsv + robberies.py",
        })

    # Gang Operations from gang_operations.tsv (all 44: 39 counting + 5 non-counting flagged)
    gang_rows = load_tsv(hashdb / "data" / "save" / "gang_operations.tsv")
    gang_list = []
    for idx, r in enumerate(gang_rows, 1):
        hv = int(r["owner_hash"], 16)
        counts = r.get("counts_for_100", "").lower() == "yes"
        gang_list.append({
            "stage_order": idx,
            "title": r["map_name"],
            "internal_key": r["owner"],
            "hash": f"0x{hv:08x}",
            "gang": r["gang"] or "other",
            "kind": r["kind"],
            "counts_for_100": counts,
            "why_not": r.get("why_not") or None,
            "category": "gang_operations",
            "giver": r["gang"] or "Gang Operations",
            "chapter": "Chapters 1-5",
            "protagonist": "Either",
            "time_sensitive": False,
            "missable_note": None,
            "requirement_type": "100% Checklist" if counts else "Optional / Missable",
            "trophy": "Pest Control" if counts else None,
            "save_target": "Stats+Enterprises+Discovery",
            "source": "gang_operations.tsv + gangs.py",
        })

    # Meditation Spots (18), Pool (7), Mini Golf (2), Arcade (4), Stunts (397)
    meditations = [
        {"stage_order": i, "title": f"Meditation Spot #{i:02d}", "internal_key": f"meditation_spot_{h:08x}",
         "hash": f"0x{h:08x}", "category": "meditation_spots", "giver": "Meditation", "chapter": "Chapters 1-5",
         "protagonist": "Either", "time_sensitive": False, "missable_note": None,
         "requirement_type": "100% Checklist", "trophy": "Positive Mental Attitude",
         "save_target": "Stats", "source": "activities.py"}
        for i, h in enumerate(activities.SPOTS, 1)
    ]

    stunts_list = []
    s_idx = 0
    for grp_name, seq in (("stunt_jumps", completiondata.STUNT_JUMPS),
                          ("base_jumps", completiondata.BASE_JUMPS),
                          ("bridges_and_knife_flights", completiondata.BRIDGES_AND_KNIFE_FLIGHTS)):
        for h in seq:
            s_idx += 1
            stunts_list.append({
                "stage_order": s_idx,
                "title": f"{grp_name.replace('_', ' ').title()} #{s_idx:03d}",
                "internal_key": f"{grp_name}_{h:08x}",
                "hash": f"0x{h:08x}",
                "stunt_group": grp_name,
                "category": "stunts",
                "requirement_type": "100% Checklist",
                "trophy": "Cunning Stunts",
                "save_target": "Stats+Discovery",
                "source": "completiondata.py",
            })

    # Collectibles summary from collectibles.tsv (all 1,012 rows)
    coll_rows = load_tsv(hashdb / "data" / "save" / "collectibles.tsv")
    coll_by_cat = {}
    for r in coll_rows:
        c = r.get("category") or "other"
        coll_by_cat[c] = coll_by_cat.get(c, 0) + 1

    # Checklist 35 lines from checklist.LINES
    checklist_targets = [
        {
            "key": ln["key"],
            "label": ln["label"],
            "section": ln["section"],
            "target": ln["of"],
            "weight_pct": ln["weight"],
            "module": ln["module"],
            "percent_qualifier": ln["qual"] if isinstance(ln["qual"], str) else f"0x{ln['qual']:08x}",
        }
        for ln in checklist.LINES
    ]

    # Collect all scanned files in hashdb for full audit provenance
    scanned_files = sorted(
        str(p.relative_to(hashdb)).replace("\\", "/")
        for p in (hashdb / "data").rglob("*")
        if p.is_file()
    )

    manifest = {
        "metadata": {
            "schema_version": "1.0.0",
            "platform": "PS5_ONLY (JSAV / ASAV v1; Xbox, VIctory, Whiplash excluded)",
            "save_garage_upstream": "NotHGM/save-garage v1.50.0 (dcdb5ef)",
            "hash_database_upstream": "NotHGM/gta6-hash-database main (3e1f798)",
            "hashdb_files_scanned": scanned_files,
            "counts": {
                "optional_side_missions_99": len(OPTIONAL_99),
                "sub_tasks_and_recorded_optional": len(sub_tasks),
                "total_script_game_completion_optional_hashes": len(OPTIONAL_99) + len(sub_tasks),
                "named_ambient_objectives": len(ambient_objectives),
                "races": len(races),
                "race_content_pool_ids": len(race_content_pools),
                "race_challenges": len(race_challenges),
                "drone_time_trials": len(drone_trials),
                "shooting_range_courses": len(shooting_ranges),
                "robbery_locations": len(robberies_list),
                "gang_operations_total": len(gang_list),
                "gang_operations_counting_for_100": sum(1 for g in gang_list if g["counts_for_100"]),
                "meditation_spots": len(meditations),
                "stunts": len(stunts_list),
                "collectibles_named_in_hashdb": len(coll_rows),
                "collectibles_by_category": coll_by_cat,
                "checklist_lines": len(checklist_targets),
            },
            "ps5_verified_structs": {
                "ScriptGameCompletion": {
                    "section_hash": "0x5299e475",
                    "array_key": "$0x7ed0c5af",
                    "sort_order": "signed_int32_ascending_unique",
                    "id_key": "$0xea0ddfb4",
                    "type_key": "$0x56a4ee91",
                    "completion_types": {"1": "Story", "2": "Optional Completed", "3": "Story + Optional Completed"},
                    "story_preservation_rule": "Never overwrite or remove existing CompletionType 1 or 3 entries.",
                },
                "ScriptAmbientObjective": {
                    "section_hash": "0x86572177",
                    "array_key": "$0xaf556d70",
                    "active_tasks_array_key": "$0x94a3467d",
                    "id_key": "$0xe30a73b2",
                    "state_key": "$0x53261866",
                    "flags_key": "$0x4b621302",
                    "states": {"0": "not_started", "1": "active", "2": "in_progress", "3": "completed"},
                    "completed_flags_bitmask": "flags | 0x41 (65)",
                    "active_list_rule": "Remove ID from $0x94a3467d whenever State transitions to 3.",
                },
                "Discovery": {
                    "section_hash": "0x940e954d",
                    "array_key": "FlagState ($0x...)",
                    "done_flag_bitmask": "0x80 (optional tasks/side missions), 0x80080 (robberies), 0x80680 (banks/payday), 0x80800 (vaults)",
                },
                "RaceFirstPlace": {
                    "Stats_section": "0x0635cbd9",
                    "per_race_rows": "raceswon >= 1, racesplayed >= raceswon, racescompleted >= 1 across all 41 activities2.RACES qualifiers",
                    "per_series_rows": "firstplacereached >= series_size, uniqueraceswon >= series_size, uniqueracesplayed >= series_size, raceswon/racesplayed/racescompleted >= series_size across all 6 RACE_GROUPS",
                    "ContentPools_section": "0xba7a26ca ($0x86ed7191 -> $0xee18971a)",
                    "ContentPools_first_place_unlocks": {
                        "finished": "0x5bf7f75e",
                        "first": "0x6d65fff1",
                        "second": "0x7437b693",
                        "third": "0xafe8c284",
                    },
                    "ContentPools_negative_unlocks_removed": {"dnf": "0xd56f86b2", "failed": "0xff6220a6"},
                    "ScriptContentPersistent_section": "0xc5c89169 ($0x0924889d)",
                    "ScriptContentPersistent_first_place_int": 1835401201,
                    "RaceChallenges_gold_medal": 4,
                    "DroneTimeTrials_completed_state": 1,
                },
                "UntouchedSections": {
                    "ScriptFlow": "0xd9851844 (NEVER modified)",
                    "ContentTags": "0x8496351d (story-chapter locks NEVER modified)",
                },
            },
        },
        "optional_side_missions": OPTIONAL_99,
        "sub_tasks_and_recorded_optional": sub_tasks,
        "ambient_objectives": ambient_objectives,
        "races": races,
        "race_content_pools": race_content_pools,
        "race_challenges": race_challenges,
        "drone_time_trials": drone_trials,
        "shooting_ranges": shooting_ranges,
        "robberies": robberies_list,
        "gang_operations": gang_list,
        "meditation_spots": meditations,
        "stunts": stunts_list,
        "checklist_targets": checklist_targets,
    }
    return manifest


def write_engine_data_module(manifest, path: Path):
    """Write engine/sidemissionsdata.py so packaged builds and runtime never need gta6-hash-database on disk."""
    lines = [
        "# Save Garage - PS5 Side Missions, 1st-Place Races & 100% Checklist Catalog.",
        "# Auto-generated by tools/gen_sidemissions_manifest.py from gta6-hash-database + Save Garage v1.50.0.",
        "# Strictly PS5 (JSAV / ASAV v1) only.",
        "",
        f"STORY_ONLY_EXCLUSIONS = frozenset({sorted(STORY_ONLY_EXCLUSIONS)!r})",
        "",
        f"DUAL_COMPLETION_IDS = frozenset({sorted(DUAL_COMPLETION_IDS)!r})",
        "",
        "OPTIONAL_99 = (",
    ]
    for m in manifest["optional_side_missions"]:
        lines.append(f"    {m!r},")
    lines.append(")")
    lines.append("")
    lines.append("SUB_TASKS = (")
    for m in manifest["sub_tasks_and_recorded_optional"]:
        lines.append(f"    {m!r},")
    lines.append(")")
    lines.append("")
    lines.append("NAMED_AMBIENT_OBJECTIVES = (")
    for m in manifest["ambient_objectives"]:
        lines.append(f"    {m!r},")
    lines.append(")")
    lines.append("")
    lines.append("MANIFEST_COUNTS = " + repr(manifest["metadata"]["counts"]))
    lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hashdb", type=Path, default=ROOT / "gta6-hash-database")
    ap.add_argument("--out", type=Path, default=ROOT / "all_side_missions_manifest.json")
    ap.add_argument("--engine-out", type=Path, default=ROOT / "engine" / "sidemissionsdata.py")
    args = ap.parse_args()
    manifest = build_manifest(args.hashdb)
    args.out.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    write_engine_data_module(manifest, args.engine_out)
    c = manifest["metadata"]["counts"]
    print(f"Wrote {args.out} ({args.out.stat().st_size:,} bytes) and {args.engine_out} ({args.engine_out.stat().st_size:,} bytes)")
    for k, v in c.items():
        if not isinstance(v, dict):
            print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
