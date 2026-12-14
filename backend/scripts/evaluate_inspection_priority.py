"""Compare inspection strategies on reviewed reports at the same report budget."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app.database import SessionLocal
from app.models.report import Report

URGENT = {"fish_kill","oil_spill","industrial_discharge"}


def main(budget):
    with SessionLocal() as db:
        rows = db.query(Report).filter(Report.satellite_status.in_(["done","unavailable","error"])).order_by(Report.created_at,Report.id).all()
        rows = [r for r in rows if (r.inspection_outcome or {}).get("outcome") in {"confirmed","no_issue_found"}]
        if not rows:
            print("No conclusive field inspections available.")
            return
        print(f"{len(rows)} conclusively inspected reports; budget {min(budget,len(rows))}. Uninspected and inconclusive reports excluded.")
        for stage in range(3):
            def priority(r):
                high = r.contamination_type in URGENT
                level = 0
                if stage>=1:
                    high |= r.risk_level=="high"
                    level = int(r.risk_level=="moderate")
                if stage==2:
                    high |= bool((r.satellite_evidence or {}).get("supports_algae_review"))
                return high,level
            ranked=sorted(rows,key=priority,reverse=True)
            confirmed=sum(r.inspection_outcome["outcome"]=="confirmed" for r in ranked[:budget])
            missed=sum(r.inspection_outcome["outcome"]=="confirmed" for r in ranked[budget:])
            print(("Citizen","Citizen + photo","Citizen + photo + satellite")[stage],f"selected confirmed={confirmed}, confirmed outside budget={missed}")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--budget",type=int,required=True)
    args=parser.parse_args()
    if args.budget<1:
        parser.error("budget must be positive")
    main(args.budget)
