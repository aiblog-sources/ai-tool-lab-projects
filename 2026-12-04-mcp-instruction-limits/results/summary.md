## Sweep: kept characters (code points) of instructions / upfront tool description
| sent | stdio instr | stdio tool | http instr | http tool |
|---|---|---|---|---|
| 1,000 | 1,000 | 1,000 | 1,000 | 1,000 |
| 2,048 | 2,048 | 2,048 | 2,048 | 2,048 |
| 2,049 | 2,049 | 2,049 | 2,049 | 2,049 |
| 4,095 | 4,095 | 4,095 | 4,095 | 4,095 |
| 4,096 | 4,096 | 4,096 | 4,096 | 4,096 |
| 4,097 | 4,096 + marker | 4,096 + marker | 4,096 + marker | 4,096 + marker |
| 4,200 | 4,096 + marker | 4,096 + marker | 4,096 + marker | 4,096 + marker |
| 8,000 | 4,096 + marker | 4,096 + marker | 4,096 + marker | 4,096 + marker |
| 32,000 | 4,096 + marker | 4,096 + marker | 4,096 + marker | 4,096 + marker |

## Unicode (8,000 code points sent)
| condition | kept code points | kept UTF-16 units | kept UTF-8 bytes | clean prefix |
|---|---|---|---|---|
| stdio-accents | 4,096 | 4,096 | 4,321 | True |
| stdio-emoji | 3,883 | 4,096 | 4,522 | True |
| http-accents | 4,096 | 4,096 | 4,321 | True |
| http-emoji | 3,883 | 4,096 | 4,522 | True |
| stdio-split-emoji | 4,095 | 4,095 | 4,095 | True |
| http-split-emoji | 4,095 | 4,095 | 4,095 | True |

## Deferred tool (20,000 characters)
| stdio-toolsearch-default | 16,384 + marker | defer_loading=True |
| stdio-toolsearch-off | 4,096 + marker | defer_loading=False |
| http-toolsearch-default | 16,384 + marker | defer_loading=True |
| http-toolsearch-off | 4,096 + marker | defer_loading=False |

## CLAUDE_CODE_MAX_MCP_DESCRIPTION_LENGTH (60,000 sent)
| 1,000 | 1,000 + marker | 1,000 + marker | 1,000 + marker |
| 8,192 | 8,192 + marker | 8,192 + marker | 8,192 + marker |
| 50,000 | 50,000 + marker | 50,000 + marker | 50,000 + marker |

## Six servers
| 6-servers-4096 | ['4,096', '4,096', '4,096', '4,096', '4,096', '4,096'] |
| 6-servers-8000 | ['4,096 + marker', '4,096 + marker', '4,096 + marker', '4,096 + marker', '4,096 + marker', '4,096 + marker'] |

## Compaction
| 1-first | request 0 | ["mcp_instructions_delta+['httpsrv', 'stdiosrv']-[]"] | {'stdiosrv': '3,000', 'httpsrv': '3,000'} |
| 1-first | request 1 | ['compact_boundary', "mcp_instructions_delta+['httpsrv', 'stdiosrv']-[]"] | {'stdiosrv': '3,000', 'httpsrv': '3,000'} |
| 2-compact | request 0 | ["mcp_instructions_delta+['httpsrv', 'stdiosrv']-[]"] | {'stdiosrv': '3,000', 'httpsrv': '3,000'} |
| 2-compact | request 1 | ['compact_boundary', "mcp_instructions_delta+['httpsrv', 'stdiosrv']-[]"] | {'stdiosrv': '3,000', 'httpsrv': '3,000'} |
| 3-after | request 0 | ["mcp_instructions_delta+['httpsrv', 'stdiosrv']-[]"] | {'stdiosrv': '3,000', 'httpsrv': '3,000'} |
| 3-after | request 1 | ['compact_boundary', "mcp_instructions_delta+['httpsrv', 'stdiosrv']-[]"] | {'stdiosrv': '3,000', 'httpsrv': '3,000'} |
| live-one-process | request 0 | ["mcp_instructions_delta+['httpsrv', 'stdiosrv']-[]"] | {'stdiosrv': '3,000', 'httpsrv': '3,000'} |
| live-one-process | request 1 | ['compact_boundary', "mcp_instructions_delta+['httpsrv', 'stdiosrv']-[]"] | {'stdiosrv': '3,000', 'httpsrv': '3,000'} |

## Keyword tool search (word in a 20,000-character deferred description)
| default | quokka at 300 | 2/2 |
| default | axolotl at 3,900 | 2/2 |
| default | pangolin at 4,300 | 0/2 |
| default | narwhal at 9,000 | 0/2 |
| default | okapi at 16,100 | 0/2 |
| max-50000 | quokka at 300 | 2/2 |
| max-50000 | axolotl at 3,900 | 2/2 |
| max-50000 | pangolin at 4,300 | 2/2 |
| max-50000 | narwhal at 9,000 | 2/2 |
| max-50000 | okapi at 16,100 | 2/2 |
(first attempt: 10 of 20 launches exited with code 2 and no output; rerun in full)

## Recall (8,000 sent, cut at 4,096)
| haiku-r1 | 10 tokens | ['CANARY-INS-00100', 'CANARY-INS-02000', 'CANARY-INS-02040', 'CANARY-INS-04000', 'CANARY-INS-04080', 'CANARY-UPF-00100', 'CANARY-UPF-02000', 'CANARY-UPF-02040', 'CANARY-UPF-04000', 'CANARY-UPF-04080'] |
| haiku-r2 | 8 tokens | ['CANARY-INS-00100', 'CANARY-INS-02000', 'CANARY-INS-02040', 'CANARY-INS-04000', 'CANARY-UPF-00100', 'CANARY-UPF-02000', 'CANARY-UPF-02040', 'CANARY-UPF-04000'] |
| sonnet-r1 | 10 tokens | ['CANARY-INS-00100', 'CANARY-INS-02000', 'CANARY-INS-02040', 'CANARY-INS-04000', 'CANARY-INS-04080', 'CANARY-UPF-00100', 'CANARY-UPF-02000', 'CANARY-UPF-02040', 'CANARY-UPF-04000', 'CANARY-UPF-04080'] |
| sonnet-r2 | 10 tokens | ['CANARY-INS-00100', 'CANARY-INS-02000', 'CANARY-INS-02040', 'CANARY-INS-04000', 'CANARY-INS-04080', 'CANARY-UPF-00100', 'CANARY-UPF-02000', 'CANARY-UPF-02040', 'CANARY-UPF-04000', 'CANARY-UPF-04080'] |

runs recorded: 81, total cost at API prices: USD 0.224
