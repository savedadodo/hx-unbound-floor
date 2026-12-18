// floor-worker.js - the HX Unbound Floor build (helix-floor/floor/build_floor2.py's stages) in the browser.
// Pyodide runs the repository's own Python on the user's stock Helix Floor 3.80.0 file, without the SHARC simulator check
// (minutes here), then compares the result's MD5 with the same mix built on a PC.
//
// In:  { stock: ArrayBuffer, options: { splash, pedal, meter, names, look, store, full, filter, live } }
// Out: { type: "progress", step, of, text } | { type: "log", text }
//      { type: "done", file, bytes: ArrayBuffer, md5, mix, reference, tested, live } | { type: "error", text }
//      live: the developer file (<file>.live.json, as build_floor2.py writes it) for helix-floor/floor/auto's live tools, or null
//      reference: "match" | "differs" | "none" (no PC build recorded for this mix); tested: the mix has run on a Floor
"use strict";

var PYODIDE = "https://cdn.jsdelivr.net/pyodide/v0.26.4/full/";
var STOCK_MD5 = "805caa03e8a30fd6ff7892f32ed5a9f4";   // Helix_Floor_v3.80.0_0x7d01f5efb.hxf
var NAMES_CSV = "helix-floor/names/real_names.csv";
var SPLASH = "helix-floor/floor/splash/unbound_boot.png";

// A mix is a letter per toggle that is on: S boot screen, P NAM Pedal + NAM Lite 16 / 14, M meter and Focus View,
// N real-gear names, L the new screens (Look A, helix-floor/floor/stage_look.py; needs M), C the NAM capture store (a
// preview: helix-floor/floor/stage_store.py; without it the NAM blocks play captures from User IR slots), F NAM Full (not
// with P; it includes the store, so a NAM Full mix has no C), I the IR/NAM filter (helix-floor/floor/ir_filter.py), V live look, a preview (the bridge port 0x03F1 with its reply
// lock, bridge_port.py, and per-block looks, block_look.py; needs M).
// (P builds the extra NAM blocks together: the layer code is laid out for the pedal kernel.)
var REFERENCE = {        // mix -> MD5 of its PC build (build_floor2.py <stock> --mix <mix>): builder_references.py writes it
  "": "e009d2794d54dc8442ae006d069f0b5f",
  "S": "34fffb9cd593922c69a717e38f36afbd",
  "P": "cd67e159318def427e99734095e8e9c5",
  "M": "42ddae6d1e818a1a26da46d83953fd6f",
  "SP": "54234136769fc600e8e75e20207c037e",
  "SM": "06cfffa67d74f448f328ebb9b8280942",
  "PM": "a096ee1a3489d71d88ee4d558e2aa95d",
  "SPM": "d754529fb5b17abb90445e8cc6edf78d",
  "N": "0da11e92c329dbae4910bfb3ba561ff0",
  "SN": "f71dc66585056ff49eda5d9bbaf4ee47",
  "PN": "745bd28e6d79cc016ec12749eb88bb30",
  "MN": "f8434b74e0cf588deeeffbaf80565bc1",
  "SPN": "44478f5e3a3a8bff4e5a3d597711e27c",
  "SMN": "a5f5c30ec12ecc275e0604c10d6f0cb9",
  "PMN": "85410347124362a48a97343bc997d222",
  "SPMN": "7313a7ca12b9c9f08f533202e5c4b19e",
  "ML": "40b7d934d13f8e6c2fd0132e4ab2d93c",
  "SML": "60813e5adf2efa6865c0d5c9379232f0",
  "PML": "157219565504581bec43fc0efcfc5e43",
  "SPML": "f44dfb7542525a3e86c70dc258afb352",
  "MNL": "1db850e42cbab0db884335fe14ef524f",
  "SMNL": "8158034bf81dd166dc082289494f5790",
  "PMNL": "14911042f1e1b2488edad3a8185ee147",
  "SPMNL": "dae865ef9477f4697af316a5ac172262",
  "C": "eec5befce3eb0c29e4775797644cabaa",
  "SC": "90b75e938867c8a272a691e8b6f7dd45",
  "PC": "a6b2f97913f8facf3c05a22c17450491",
  "MC": "99123bef1c076e05667fc4feebb859da",
  "SPC": "75c84c1ab74b5858e30961cd38aa0f90",
  "SMC": "28d448238798665235c4d72d656ecd7d",
  "PMC": "4f16b2c44c24aef22cdbcee51b77c84e",
  "SPMC": "99997bf61afb1287956e34fa410784be",
  "NC": "2743cfda628366efdb3ed3712d0af15c",
  "SNC": "06a1ee755323f1015fafce9e0cac385a",
  "PNC": "aa3df6743e446b0e6635d68592c9593a",
  "MNC": "262f8ad2f2f3bf917d53f005c64cbaee",
  "SPNC": "419c385fa2571cd59be8f02955350cc9",
  "SMNC": "56aa9d634640e33d95a78faeae1feab6",
  "PMNC": "56287cbc6a9b28e9e99d4df4ce86c320",
  "SPMNC": "2791891e85cee01bc2b51ed923314f60",
  "MLC": "2a4649be441462b4d178c6c79e66b639",
  "SMLC": "c4c39229fb1bc4ec74f9655e3c90d605",
  "PMLC": "8ba1724a6095ae17c7e3aa60f774b1e3",
  "SPMLC": "e8ab806d0686e58ee3c462ea080e6c53",
  "MNLC": "60a7dac4ca182d9433d3ed7447484df7",
  "SMNLC": "24e8c26709c331cf85988db669d6b3a6",
  "PMNLC": "e0143cba8428853086f506e720945bb1",
  "SPMNLC": "d11cc06103fcd0e4a7e9921d029ef17c",
  "F": "3393ce1faf0afb96685baa0ec4d95680",
  "SF": "4e449d32a9ee12a045505cf5a1ef8330",
  "MF": "d8db126ea74a2dfac5a5580f7d3521e7",
  "SMF": "eb983f3d97aec7d34dfaf9079f3b8375",
  "NF": "a9236fd428cb1b034a31c8f66792b1a5",
  "SNF": "d954e39263565e61776d2c758c0cd1f6",
  "MNF": "e4419fbd285cd4ecbfc7f035c74bb5b8",
  "SMNF": "b94268232f8c5c2e1579c6dc01b1d18d",
  "MLF": "052c1bd3f3464e932faa9e4cd60ea364",
  "SMLF": "dbf66449d02a63b6d087ebe4a98729b3",
  "MNLF": "2910dcf880d722f220b440e45b40173c",
  "SMNLF": "2e35d63c87d4012abe65ca5da69f835d",
  "I": "2cd3086522bc5e88fe7740544d6d820e",
  "SI": "24413155ecfe9ed2109559151f7e900a",
  "PI": "9403e65621bbe605c10ee49d5c5c9b47",
  "MI": "4b40b404ca8ee29dd1d8ea35f863e2df",
  "SPI": "839c911e3b103a5ae421f83474a0d5e4",
  "SMI": "c094570682ae955bb3b1d2da0cef6bd8",
  "PMI": "d1896f45347646dd8b2401c7fb78d055",
  "SPMI": "afaf2c589414d06f2a21a101f5e1ea91",
  "NI": "9142716418b33b5a27a7314b20eb0121",
  "SNI": "1ef033e8d2a6a8dbfe1b3f677d934d22",
  "PNI": "b59fc34b04314e03de5d33f9858ba892",
  "MNI": "1ba8dcbc4dae9bd9e4f4e3daa7620b04",
  "SPNI": "cb125781bb881c5bcccd8c5c52b14af6",
  "SMNI": "36c4398c93ba3d5e5cc380b33ea4134f",
  "PMNI": "2dc81f78fdffeaafb3fb1b87ab8561ce",
  "SPMNI": "0a992b5f667cfd720bc7e7c22cb0c7c5",
  "MLI": "c1e530a20e5abdabea524e4a18f7771e",
  "SMLI": "03a31ca7b667293ea7f1c1d5016d1cdc",
  "PMLI": "a481c0a6504ea3678dd5b9764d77ae25",
  "SPMLI": "4ee1807defb554091d7ebf0e447a5781",
  "MNLI": "2be8813f3f661b2bcf37914eecba2ac9",
  "SMNLI": "113350738b2790dbb9438653f259ac56",
  "CI": "e7fc1f71b86eccfaf301c01d5cab2dcb",
  "SCI": "1bc32da51a65bc7190d77d35228b0b80",
  "PCI": "728e1bb5304714a098afd3d070783b38",
  "MCI": "aa36b1bfcfb124d3f87567e703dfc342",
  "SPCI": "8b8b47e7fac37fef08be336a04624b6f",
  "SMCI": "18a10f00eea37530942507a561e22f23",
  "PMCI": "460974949f1014ac90c13eb02502d643",
  "SPMCI": "ad0967fdc39d913fe601548b296194f0",
  "NCI": "4a295846c64e622363b08b18b64ad5ca",
  "SNCI": "cee490738bf50e847b9c9b482366397c",
  "PNCI": "14795320c53169f5c263e50d2f6c51e9",
  "MNCI": "2959fc784bc5686902189b1da751acef",
  "SPNCI": "156e4c65762ae610117f45ddd7d68c0f",
  "SMNCI": "a76cb15bd874b57dae097af496f68ebf",
  "PMNCI": "0ad138c9caac7bfcd4d21cf246e02995",
  "SPMNCI": "6bcead830c358e2a9ff89e9aea38df7b",
  "MLCI": "e9cfdcc4586b64f6c371bb3ddeea8aa1",
  "SMLCI": "bad609e64174b8d9048af3535645afc6",
  "PMLCI": "66fd189ccc778d5a156a3fd73265ae73",
  "SPMLCI": "009d6b199d36785630bdb97ad95f602a",
  "MNLCI": "f83892d79330f94c5c7f08f52f4a53fa",
  "SMNLCI": "0bdeb0536bcd73154f4326731689edec",
  "PMNLCI": "01532f36d916c963c0ac2b032951f316",
  "SPMNLCI": "af75f0a05ea588d2d46c8b6a468e13bb",
  "FI": "94c24cd28996ef4c90944e0caa0e9313",
  "SFI": "93ff2a65ebc7bed7324522a4f35251a1",
  "MFI": "14528e2bc62272b09daff9f2524e008e",
  "SMFI": "f7cb83aa779fa191d5929fb7608740db",
  "NFI": "5e8ccf93fb44383afc1dedc92fc01327",
  "SNFI": "89428d1c8ccfd518e8e021e787c15f6e",
  "MNFI": "c1b71155c29b70257def6c458bd0f5c0",
  "SMNFI": "7864c9daf250beabee2b123e3d501477",
  "MLFI": "4a115aad47084e57a5e60f5c4fc6977d",
  "SMLFI": "5d2d0b7c04754df51c5b16e820128d4c",
  "MNLFI": "5d6631471dcc83bcf3c36a545d614df1",
  "SMNLFI": "ed33ef94e9d1fa65d1cae97d92924425",
  "MV": "637275b6eae06557a0a92351d3edda11",
  "SMV": "b41d6b91b70ef130a6f39e095b87df21",
  "PMV": "8312a32e3f58d0b5d0f5c18de3dcab79",
  "SPMV": "526d1c2ca1f3a0c8ddf70304775b6d2e",
  "MNV": "700227c349c3ac8a7a3c416d5d1f7a35",
  "SMNV": "4601258c68df27901dbc6a216c46971c",
  "PMNV": "fe0a242cec1786858d8e8b2a56776be2",
  "SPMNV": "f9ed7d0659cd9d31034620a1cc4001a0",
  "MLV": "0311e9ec2c42cefdd35be1d8f80dd807",
  "SMLV": "5e2d0f1b81b97dd4a665c3635fa59f6e",
  "PMLV": "a2c0a227664c529d50503db812afff49",
  "SPMLV": "13262215234d33464a7fe27c507ed0b4",
  "MNLV": "4a7c24aa4520d6063076dad0f7baa0ae",
  "SMNLV": "51ef7f172c62a765e11d1e8ef40bb48c",
  "PMNLV": "218c8f767f463afde51f11bf937b6aec",
  "SPMNLV": "56e51ae0705a2cc5ebb4b6e0b572710c",
  "MCV": "f6f800146d2486b8fe29101f5336afb8",
  "SMCV": "0c98106ba5e1b2677559a9f39f490519",
  "PMCV": "e05b975467b47003be001bd8acb18de4",
  "SPMCV": "549df3ecfae07e0811d409850103dc7a",
  "MNCV": "8e477057688501a2d0b4e00d613954ac",
  "SMNCV": "6c203c41d622519bc2eeda8ec07859b8",
  "PMNCV": "c1e935d949da33bb76a2c2b45eef086f",
  "SPMNCV": "3d061b8a744a357ce76c48f4a3f53107",
  "MLCV": "0a26664494379b46e6e249911c5d7d79",
  "SMLCV": "02c2859ea6b2ae76a6e0f31cf9fa2c64",
  "PMLCV": "cdbe75a30941ebc3cdaa1f428d61cd5d",
  "SPMLCV": "b339ecfb77bf2da3865c43df2a10d4f2",
  "MNLCV": "bc5ee5b1ccec3345b5ae56a70b34e05d",
  "SMNLCV": "3d587c507cd9d30bfd60faaf2b2c51c9",
  "PMNLCV": "8d958ecda89cf7eb04038af9eee8b229",
  "SPMNLCV": "18a93b5f87edb19566575d8490034bbd",
  "MFV": "95f98290ae9a833513c16a7b78b7efc6",
  "SMFV": "0b203539c98365006c755f8180c70bc2",
  "MNFV": "ca143877470cda684327ba6ed5bfd6b7",
  "SMNFV": "39c201a73241c88bac65cf5b32adb731",
  "MLFV": "b381b0022e1b971849ace76f5a0dee12",
  "SMLFV": "2d2ca2bfd705677d00668f0d83f94cf5",
  "MNLFV": "4581dc8a871aa9a76822d45f22f9eb7c",
  "SMNLFV": "a9cec931f0c709d5872bfc5db5983cc2",
  "MIV": "15357cacf719de7920d1f54784901013",
  "SMIV": "198374a97596fc38dc37dab3da35d55a",
  "PMIV": "4f27c6e17bd9101eec7702ef83fdfeff",
  "SPMIV": "2b6173857fe9dbed5c1ebcb21bbab5dd",
  "MNIV": "b410fc75ff05dceff31bdcd69ca81154",
  "SMNIV": "45821278829aff7490a7a5f441ccfa9a",
  "PMNIV": "cd351e58c1ca8528492f8e048bdc4a42",
  "SPMNIV": "b2d89e14fedeb826d495c1bd6e21fd6c",
  "MLIV": "5eb276a0d698ba11165c6915bda39333",
  "SMLIV": "39bc120327f732c533b4da0bc3812f42",
  "MNLIV": "4494ec0a57bac055205aba79f1168a88",
  "SMNLIV": "55526c695c9b3dfe9b974523c4bb63fc",
  "MCIV": "4209e8c912e721bee155b055f9345afe",
  "SMCIV": "3c06d8dc9d21f01dc2adc6d9985dd225",
  "PMCIV": "130567c2ba098da4f75f0c91a464f401",
  "SPMCIV": "818fae7a7e1c0073aa3d9e414ca344f0",
  "MNCIV": "3a5edcce07e89c0304a5cb96bf3d98cf",
  "SMNCIV": "cd0b3d941743acd29167ae5fbd989e45",
  "PMNCIV": "4a1a49b421bfefde9839e4627395633b",
  "SPMNCIV": "11a389bbc14a17401656d109e88699f4",
  "MLCIV": "256754e4efc14ba2d6614ffc4f01e21a",
  "SMLCIV": "ee577ab465d86f0671b04a75746a8bad",
  "PMLCIV": "1ffef8a3af19cf7292b9ca7d7d953804",
  "SPMLCIV": "cf56ceede67c1ae895ab1bd0a8960bbc",
  "MNLCIV": "c6507a1537976328dd5f48e45fd4b910",
  "SMNLCIV": "2893aba004d4949652a5238849e9eea7",
  "PMNLCIV": "933ca884efb5877be4ed23d1f712d93a",
  "SPMNLCIV": "b73cf024b1d14e9c485bbec2257c5178",
  "MFIV": "c5f752710aacb04cf3cc56de2b05eff2",
  "SMFIV": "24939431c1f9c7779a5eb3f7810cd427",
  "MNFIV": "f22491e27387b23022cda95c18e1532f",
  "SMNFIV": "11e96a66aba9e0a1d841e347ac4a421d",
  "MLFIV": "9645b4e009978594300d94cd2b98843d",
  "SMLFIV": "3a238b9c99c9a8451fac03bf1d0f2d7b",
  "MNLFIV": "7345f8bf590df4bdab93a539b811aa0e",
  "SMNLFIV": "58b0ff9709ccd1e5a0a2ec6d7ed6b8c9",
};
var TESTED = {          // mix -> MD5 of the build that was run on a Helix Floor
  "SPMLI": "4ee1807defb554091d7ebf0e447a5781",
};
// The fingerprint of what the builds read (SOURCES, FULL_SOURCES, NAMES_CSV, SPLASH, BASE_ENV, TOGGLE_ENV; build_floor2.py)
// when REFERENCE was made.
// tests/test_floor_web_build.py fails when they change: rebuild the table with helix-floor/scripts/builder_references.py.
var INPUTS_SHA256 = "139ce422b03ee93a68aedf6d691b9405a4d229e564827edb442630630a3a1794";

// Every build: the faster two-NAM kernel layout, the DSP rewrites, the editor's screen mirror, the stopped-clock fix and
// the model tables in SDRAM. The store (C) puts the captures store in the cave hole the tables leave
// (helix-floor/floor/stage_store.py) as the lite store's release (build_floor2.py store_mix_env: the Lite kinds, the
// store's title, the Lite kernels on the pool, the release profile), so the NAM A2 Lite, NAM Pedal and NAM Lite 16 / 14
// blocks play their captures from the store; without it they play them from User IR slots.
// (NAM Full: its own kernel and models replace the layout's, it has the store (build_floor2.py --mix's own) and --full
// sets its own profile: FULL_DROPS; build_floor2.py --mix adds the DSP rewrites.)
var BASE_ENV = {
  NAM_KERNEL: "nam_floor5", NAM_MAX_BLOCKS: "16", NAM_DIAG: "1",      // NAM_DIAG: no simulator check
  NAM_PAIR: "1", NAM_NOSENT: "1", NAM_LB_B0: "2", NAM_DSP_COST: "3250",
  NAM_SCREEN_MIRROR: "1", NAM_CLK_STOP: "1",
  NAM_TABLES_SDRAM: "1",
};
var TOGGLE_ENV = {
  pedal: { NAM_PEDAL: "1", NAM_LAYERS: "1" },        // NAM Pedal, NAM Lite 16 and NAM Lite 14
  meter: { NAM_DSP_METER: "1", NAM_FOCUS_VIEW: "1", NAM_EMMC_ART: "1" },
  names: { NAM_NAMES: "/work/names.csv" },
  store: { NAM_STORE_CMD: "1", NAM_STORE_EMMC: "1",  // the NAM capture store (a preview; NAM Full has it too)
           NAM_STORE_LITE: "1", NAM_STORE_TITLE: "1", NAM_LITE_POOL: "1", NAM_RELEASE: "1" },
  full: {},                                          // NAM Full (build_floor2.py --mix: its --full image)
  filter: { NAM_IR_FILTER: "1" },                    // IR/NAM filter: knob 1 of IR and NAM blocks keeps to slots of their kind
  live: { NAM_BRIDGE_PORT: "1", NAM_BLOCK_LOOK: "1" },  // live look: HX Edit Unbound's tools beside HX Edit, per-block looks
};
var FULL_DROPS = ["NAM_PAIR", "NAM_NOSENT", "NAM_LB_B0", "NAM_DSP_COST",            // (build_floor2.py MIX_FULL_DROPS)
                  "NAM_STORE_LITE", "NAM_STORE_TITLE", "NAM_LITE_POOL", "NAM_RELEASE"];  // (its store_mix_env: not with F)

// What the build reads, relative to the repository root (the page sits in floor-web/).
var SOURCES = [
  "helix-floor/floor/upstream.py",
  "helix-floor/floor/arm_guards.py",
  "helix-floor/floor/ir_title.py",
  "helix-floor/floor/screen_mirror.py",
  "helix-floor/floor/dsp_meter.py",
  "helix-floor/floor/focus_emmc.py",
  "helix-floor/floor/block_look.py",
  "helix-floor/floor/bridge_port.py",
  "helix-floor/floor/clk_stop.py",
  "helix-floor/floor/ir_filter.py",
  "helix-floor/floor/settings.py",
  "helix-floor/floor/partition_guard.py",
  "helix-floor/floor/spec555.py",
  "helix-floor/floor/unbound_info.py",
  "helix-floor/floor/floor_hxf.py",
  "helix-floor/floor/nam_floor.py",
  "helix-floor/floor/nam_floor2.py",
  "helix-floor/floor/nam_floor3.py",
  "helix-floor/floor/nam_floor5.py",
  "helix-floor/floor/nam_pedal.py",
  "helix-floor/floor/nam_cost.py",
  "helix-floor/floor/stage_slots.py",
  "helix-floor/floor/stage_slots2.py",
  "helix-floor/floor/stage_model.py",
  "helix-floor/floor/stage_kernel.py",
  "helix-floor/floor/stage_main.py",
  "helix-floor/floor/stage_dsp_opt.py",
  "helix-floor/floor/dsp_opt_port.py",
  "helix-floor/floor/dsp_opt_floor.json",
  "helix-floor/floor/stage_splash.py",
  "helix-floor/floor/build_floor.py",
  "helix-floor/floor/fn_run.py",
  "helix-floor/floor/build_staged.py",
  "helix-floor/floor/build_test2b.py",
  "helix-floor/floor/build_test2c.py",
  "helix-floor/floor/m4/floor_dsp_meter.bin",
  "helix-floor/floor/m4/floor_dsp_meter.json",
  "helix-floor/floor/m4/floor_mirror.bin",
  "helix-floor/floor/m4/floor_mirror.json",
  "helix-floor/floor/m4/focus_emmc.bin",
  "helix-floor/floor/m4/block_look.bin",
  "helix-floor/floor/m4/block_look.json",
  "helix-floor/floor/m4/bridge_port.bin",
  "helix-floor/floor/m4/bridge_port.json",
  "helix-floor/floor/m4/ir_filter.bin",
  "helix-floor/floor/m4/ir_filter.json",
  "helix-floor/floor/m4/ir_filter_lite.bin",         // (NAM_STORE_LITE's variant: every store build)
  "helix-floor/floor/m4/ir_filter_lite.json",
  "helix-floor/floor/m4/ir_filter.s",                // (ir_filter.check_store_constants: the store equates the filter reads)
  "helix-floor/floor/m4/settings.bin",
  "helix-floor/floor/m4/settings.json",
  "helix-floor/floor/m4/unbound_info.bin",
  "helix-floor/floor/m4/unbound_info.json",
  "helix-floor/floor/stage_store.py",          // the captures store without NAM Full (stage_main loads it)
  "helix-floor/floor/nam_store.py",
  "helix-floor/floor/fn_hole.py",
  "helix-floor/floor/nam_afb.py",                    // the feed host (nam_afb.build_host)
  "helix-floor/floor/nam_title.py",                  // the store's title
  "helix-floor/floor/m4/nam_store_cmd.bin",
  "helix-floor/floor/m4/nam_store_cmd.json",
  "helix-floor/floor/m4/nam_store_emmc.bin",
  "helix-floor/floor/m4/nam_store_emmc.json",
  "helix-floor/floor/m4/nam_store_cmd_lite.bin",     // (NAM_STORE_LITE's variants: every store build)
  "helix-floor/floor/m4/nam_store_cmd_lite.json",
  "helix-floor/floor/m4/nam_store_emmc_lite.bin",
  "helix-floor/floor/m4/nam_store_emmc_lite.json",
  "helix-floor/floor/m4/nam_title_lite.bin",
  "helix-floor/floor/m4/nam_title_lite.json",
  "helix-floor/floor/m4/nam_afb_host.bin",
  "helix-floor/floor/m4/nam_afb_host.json",
  "helix-floor/floor/m4/nam_afb_host_debug.bin",     // (its debug twin: a PC --mix build only; nam_afb lists both)
  "helix-floor/floor/m4/nam_afb_host_debug.json",
  "helix-floor/floor/m4/nam_afb.s",                  // (nam_afb.sb_check reads its SB_* equates at build time)
  "helix-floor/floor/m4/unbound_info_fn6c.bin",
  "helix-floor/floor/m4/unbound_info_fn6c.json",
  "helix-floor/floor/stage_look.py",            // Look A: its parts compiled ahead of time (m4/look_a.json lists them)
  "helix-floor/floor/look_layout.py",
  "helix-floor/floor/m4/look_a.json",
  "helix-floor/floor/m4/look_header.bin",
  "helix-floor/floor/m4/look_font.bin",
  "helix-floor/floor/m4/look_panel.bin",
  "helix-floor/floor/m4/look_panel_far.bin",
  "helix-floor/floor/m4/io_meter.bin",
  "helix-floor/floor/m4/look_reset.bin",
  "helix-floor/floor/m4/m0_idle.bin",
  "helix-floor/floor/m4/look_boot_1001fb34.bin",
  "helix-floor/floor/m4/look_boot_1001fedc.bin",
  "tools/hxf.py",
  "tools/l6ia.py",
  "tools/l6ia_verify.py",
  "tools/patch_amp.py",
  "tools/kit_patch_amp.py",
  "tools/sharc/entry4_blob.py",
  "tools/sharc/nam_lite.py",
  "tools/sharc/nam_multi.py",
  "tools/sharc/nam_multi_kernel.asm",
  "tools/sharc/nam_pack.py",
  "tools/sharc/sasm.py",
  "tools/sharc/ssim.py",
];
// NAM Full's build (build_floor2.py --mix ...F): fetched by the first NAM Full build only, not at page load
var FULL_SOURCES = [
  "helix-floor/floor/stage_full.py",                 // (stage_main loads it with NAM_FULL=1)
  "helix-floor/floor/a2_ref.py",
  "helix-floor/floor/build_floor2.py",
  "helix-floor/floor/fn1_arm_facts.py",
  "helix-floor/floor/fn1_layout.py",
  "helix-floor/floor/fn2_checks.py",
  "helix-floor/floor/fn2_ep.py",
  "helix-floor/floor/fn2_layout.py",
  "helix-floor/floor/fn6_island.py",
  "helix-floor/floor/fn6_relink.py",
  "helix-floor/floor/fn6a_images.py",
  "helix-floor/floor/fn6a_island.py",
  "helix-floor/floor/fn6b_f0l.py",
  "helix-floor/floor/fn6b_images.py",
  "helix-floor/floor/fn6b_island.py",
  "helix-floor/floor/fn6c_checks.py",
  "helix-floor/floor/fn6c_images.py",
  "helix-floor/floor/fn6c_tone.py",
  "helix-floor/floor/fn_arm_checks.py",
  "helix-floor/floor/fn_irq.py",
  "helix-floor/floor/fn_link_hook.py",
  "helix-floor/floor/fn_overlay.py",
  "helix-floor/floor/fn_profile.py",
  "helix-floor/floor/fullnam_cost.py",
  "helix-floor/floor/fullnam_guard.py",
  "helix-floor/floor/fullnam_lock.py",
  "helix-floor/floor/fullnam_route.py",
  "helix-floor/floor/nam_full2_floor.py",
  "helix-floor/floor/nam_full_floor.py",
  "helix-floor/floor/nam_full_raw.py",
  "helix-floor/floor/nam_full_simd.py",
  "helix-floor/floor/stallmap.py",
  "helix-floor/floor/t2_layout.py",
  "helix-floor/floor/fn_chip_pre.py",                 // (fn6a_images reads its text)
  "helix-floor/floor/fn_meter.py",                    // (fn6_relink / fn6b_f0l import it only for --meter with NAM Full, a PC test image)
  "helix-floor/floor/auto/floor_emmc.py",            // (fn6c_checks reads its store constants from its text)
  "helix-floor/floor/m4/nam_afb.bin",
  "helix-floor/floor/m4/nam_afb.json",
  "helix-floor/floor/m4/nam_afb_lite.bin",
  "helix-floor/floor/m4/nam_afb_lite.json",
  "helix-floor/floor/m4/nam_title.bin",
  "helix-floor/floor/m4/nam_title.json",
];

var DRIVER = [
  "import contextlib, hashlib, io, os, runpy, sys",
  "os.chdir('/repo')",
  "sys.modules['capstone'] = None          # (listing only; not in Pyodide)",
  "def setenv(pairs):",
  "    for k in [k for k in os.environ if k.startswith('NAM_')]:",
  "        del os.environ[k]",
  "    os.environ.update(pairs)",
  "    # the stages' modules read NAM_* when first imported: forget them, so each build sees its own toggles",
  "    for n, m in list(sys.modules.items()):",
  "        if str(getattr(m, '__file__', '') or '').startswith('/repo/'):",
  "            del sys.modules[n]",
  "def run(argv):",
  "    out = io.StringIO()",
  "    sys.argv = list(argv)",
  "    try:",
  "        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):",
  "            runpy.run_path(argv[0], run_name='__main__')",
  "    except SystemExit as e:",
  "        if e.code not in (None, 0):",
  "            raise RuntimeError(out.getvalue() + str(e.code))",
  "    return out.getvalue()",
  "def md5(path):",
  "    return hashlib.md5(open(path, 'rb').read()).hexdigest()",
].join("\n");

var py = null, fullLoaded = false;                   // fullLoaded: FULL_SOURCES fetched (by the first NAM Full build)

function post(m, t) { self.postMessage(m, t || []); }

async function put(rel) {
  var r = await fetch("../" + rel);
  if (!r.ok) throw new Error("Could not load " + rel + " (" + r.status + ")");
  var data = new Uint8Array(await r.arrayBuffer());
  py.FS.mkdirTree("/repo/" + rel.split("/").slice(0, -1).join("/"));
  py.FS.writeFile("/repo/" + rel, data);
}

async function boot() {
  importScripts(PYODIDE + "pyodide.js");
  var p = await loadPyodide({ indexURL: PYODIDE });
  await p.loadPackage(["numpy", "pillow"]);
  py = p;
  try {
    for (var i = 0; i < SOURCES.length; i++) await put(SOURCES[i]);
    await put(SPLASH);
  } catch (e) { py = null; throw e; }
  py.runPython(DRIVER);
}

function mixOf(o) {
  return (o.splash ? "S" : "") + (o.pedal ? "P" : "") + (o.meter ? "M" : "") + (o.names ? "N" : "") + (o.look ? "L" : "") +
    (o.store ? "C" : "") + (o.full ? "F" : "") + (o.filter ? "I" : "") + (o.live ? "V" : "");
}

// The build's environment (build_floor2.py --mix sets the same: MIX_BASE_ENV, MIX_STORE, MIX_TOGGLE_ENV, MIX_FULL_DROPS)
function envOf(o) {
  var env = Object.assign({}, BASE_ENV);
  Object.keys(TOGGLE_ENV).forEach(function (k) { if (o[k]) Object.assign(env, TOGGLE_ENV[k]); });
  if (o.full) {                                      // NAM Full has the store, with --full's own profile
    Object.assign(env, TOGGLE_ENV.store);
    FULL_DROPS.forEach(function (k) { delete env[k]; });
  }
  return env;
}

async function build(stock, options) {
  if (options.full && options.pedal) throw new Error("NAM Full already includes NAM Pedal and Lite blocks: switch NAM Pedal and Lite blocks off.");
  if (options.look && !options.meter) throw new Error("The new screens need the DSP meter and Focus View: switch it on too.");
  if (options.live && !options.meter) throw new Error("Live look needs the DSP meter and Focus View: switch it on too.");
  if (options.look && options.pedal && options.filter && (options.names || options.live) && !options.store && !options.full)
    throw new Error("The new screens, NAM Pedal and Lite blocks and the IR/NAM filter, with real-gear names or live look, do not fit in the firmware's free room together without the NAM store: with the store their modules move into the larger space the store build makes, so switch the NAM store on (or one of them off).");
  if (options.full) options = Object.assign({}, options, { store: false });   // NAM Full already includes the NAM store (no C)
  var mix = mixOf(options), n = 0;
  var total = options.full ? 2 : 8 + (options.splash ? 1 : 0) + (options.look ? 1 : 0);
  function step(text) { post({ type: "progress", step: ++n, of: total, text: text }); }
  step("Loading Python and the build tools (first time: about a minute)");
  if (!py) await boot();
  if (options.full && !fullLoaded) {
    for (var i = 0; i < FULL_SOURCES.length; i++) await put(FULL_SOURCES[i]);
    fullLoaded = true;
  }
  var run = py.globals.get("run"), md5 = py.globals.get("md5");
  var env = envOf(options);
  if (options.full) env.NAM_STAGE_DIR = "/work/fn";  // (build_floor2.py's stage files)
  py.globals.get("setenv")(py.toPy(new Map(Object.entries(env))));
  py.FS.mkdirTree("/work");
  py.FS.writeFile("/work/stock.hxf", new Uint8Array(stock));
  if (options.names) {
    await put(NAMES_CSV);
    py.FS.writeFile("/work/names.csv", py.FS.readFile("/repo/" + NAMES_CSV));
  }
  var got = md5("/work/stock.hxf");
  if (got !== STOCK_MD5) {
    throw new Error("This is not Line 6's Helix Floor 3.80.0 file (" + got + "). You need " +
      "Helix_Floor_v3.80.0_0x7d01f5efb.hxf, unchanged.");
  }
  var F = "helix-floor/floor/", cur = "/work/s0.l6ia", k = 0;
  function stage(text, argv) {                       // argv(in, out)
    step(text);
    var next = "/work/s" + (++k) + ".l6ia";
    post({ type: "log", text: run(py.toPy(argv(cur, next))) });
    try { py.FS.unlink(cur); } catch (e) { /* (memory) */ }
    cur = next;
  }
  var live = null;                                   // the live tools' addresses for this image (stage_main writes it)
  if (options.full) {
    // NAM Full: build_floor2.py's own sequence, the command its REFERENCE MD5 comes from on a PC (its clean stages, the
    // NAM Full steps, the boot screen, the new screens, the packing), in one step
    step("Building the firmware with NAM Full (several minutes; the browser may look stuck)");
    py.FS.mkdirTree("/work/fn");
    try {
      post({ type: "log", text: run(py.toPy([F + "build_floor2.py", "/work/stock.hxf", "--mix", mix, "-o", "/work/fn/out.hxf"])) });
      live = JSON.parse(py.FS.readFile("/work/fn/out.hxf.live.json", { encoding: "utf8" }));
      py.FS.rename("/work/fn/out.hxf", "/work/out.hxf");
    } finally {
      py.runPython("import shutil; shutil.rmtree('/work/fn', ignore_errors=True)");   // (memory: its stage files)
    }
  } else {
    step("Unpacking your stock file");
    run(py.toPy(["tools/hxf.py", "unpack", "/work/stock.hxf", cur]));
    stage("Making room in the DSP memory", function (a, b) { return [F + "stage_slots2.py", a, b]; });
    stage("Adding the NAM model", function (a, b) { return [F + "stage_model.py", a, b]; });
    stage("Assembling the NAM kernel", function (a, b) { return [F + "stage_kernel.py", a, b]; });
    stage("Patching the main program", function (a, b) { return [F + "stage_main.py", a, b]; });
    try {
      var liveText = py.FS.readFile(cur + ".live.json", { encoding: "utf8" });
      live = JSON.parse(liveText); py.FS.unlink(cur + ".live.json");
      py.FS.writeFile("/work/live.json", liveText);  // (stage_look reads the meter's addresses from it)
    } catch (e) { }
    var v = run(py.toPy(["tools/l6ia_verify.py", cur]));
    if (v.indexOf("ALL OK") < 0) throw new Error("The firmware check failed:\n" + v);
    stage("Adding the faster DSP code", function (a, b) { return [F + "stage_dsp_opt.py", a, b, F + "dsp_opt_floor.json"]; });
    if (options.splash) stage("Adding the boot screen", function (a, b) { return [F + "stage_splash.py", a, b, SPLASH]; });
    if (options.look) {
      if (!live) throw new Error("The build left no addresses for the new screens (no .live.json).");
      stage("Adding the new screens", function (a, b) { return [F + "stage_look.py", "--l6ia", a, b, "--live", "/work/live.json"]; });
    }
    step("Packing the firmware file (checks every partition's size)");
    post({ type: "log", text: run(py.toPy([F + "floor_hxf.py", "pack", cur, "/work/out.hxf", "--donor", "/work/stock.hxf"])) });
  }
  var out = md5("/work/out.hxf");
  if (live) live.hxf_md5 = out;                      // as build_floor2.py writes <out.hxf>.live.json
  var bytes = py.FS.readFile("/work/out.hxf");
  ["/work/out.hxf", cur, "/work/stock.hxf", "/work/live.json"].forEach(function (p) { try { py.FS.unlink(p); } catch (e) { } });
  var buf = bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength);
  var ref = REFERENCE[mix];
  post({ type: "done", file: "Helix_Floor_v3.80.0_UNBOUND" + (mix ? "_" + mix : "") + ".hxf", bytes: buf, md5: out, mix: mix,
         live: live ? JSON.stringify(live, null, 1) : null,
         reference: !ref ? "none" : ref === out ? "match" : "differs", tested: TESTED[mix] === out }, [buf]);
}

self.onmessage = function (ev) {
  build(ev.data.stock, ev.data.options).catch(function (err) { post({ type: "error", text: String(err && err.message || err) }); });
};
