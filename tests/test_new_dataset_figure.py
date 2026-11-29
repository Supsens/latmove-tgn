import csv
import xml.etree.ElementTree as ET

from scripts.final_result_figures import transfer_card


def test_primary_cohort_rank_cells_match_table_despite_order_and_ties():
    models=["graph","neural_no_graph","logistic","xgb_current","xgb_history"]
    rows=[dict(source="Security-Gym v4.1",cohort="full SSH",arm=m,rank=str(r),
               average_precision=str(v),events="246",positives="199")
          for m,r,v in zip(models,[5,1,1,1,4],[.6189,.8089,.8089,.8089,.7411])]
    chart=ET.fromstring(transfer_card(rows[::-1]))
    cells=chart.findall(".//*[@data-arm]")
    assert chart.find("{*}desc").text and len(cells)==5
    assert {x.get("data-arm"):(x.get("data-rank"),x.get("data-ap")) for x in cells}=={
        r["arm"]:(r["rank"],r["average_precision"]) for r in rows}
