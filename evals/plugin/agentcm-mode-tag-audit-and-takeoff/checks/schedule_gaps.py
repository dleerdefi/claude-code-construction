#!/usr/bin/env python3
"""schedule-gaps: graded from the trace and the requests the stand-in API received."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_checks"))
import agentcm_trace as t

t.check_schedule_gaps({'room': (0, 1, 1, 'no schedule', 0), 'window': (15, 0, 0, 'no accepted', 15)}, [('DOOR SCHEDULE', 'A-601')])
