# Cost guard: a monthly budget on the whole tenancy that emails the
# account owner as soon as ANY real charge appears (actual spend >= 1).
#   python 17_budget.py          show budgets + alert rules
#   python 17_budget.py create   create the guard (skips if it exists)
import sys
import oci

NAME = "lab-zero-spend-guard"
cfg = oci.config.from_file()
tenancy = cfg["tenancy"]
bc = oci.budget.BudgetClient(cfg)
m = oci.budget.models


def show():
    for b in bc.list_budgets(compartment_id=tenancy, target_type="ALL").data:
        print(f"budget {b.display_name}: amount {b.amount}/month, "
              f"actual spend {b.actual_spend}, forecast {b.forecasted_spend}, "
              f"state {b.lifecycle_state}")
        for r in bc.list_alert_rules(budget_id=b.id).data:
            print(f"  alert {r.display_name}: {r.type} >= {r.threshold} "
                  f"({r.threshold_type}), email set: {bool(r.recipients)}")


def create():
    have = [b for b in bc.list_budgets(compartment_id=tenancy,
                                       target_type="ALL").data
            if b.display_name == NAME]
    if have:
        print("guard already exists")
        return show()
    email = oci.identity.IdentityClient(cfg).get_user(cfg["user"]).data.email
    b = bc.create_budget(m.CreateBudgetDetails(
        compartment_id=tenancy, display_name=NAME,
        description="Always Free lab: alert on any real charge",
        amount=100, reset_period="MONTHLY",
        target_type="COMPARTMENT", targets=[tenancy])).data
    for kind in ("ACTUAL", "FORECAST"):
        bc.create_alert_rule(b.id, m.CreateAlertRuleDetails(
            display_name=f"any-{kind.lower()}-charge", type=kind,
            threshold=1, threshold_type="ABSOLUTE",
            recipients=email,
            message="OCI lab: a real charge appeared. Check Cost Analysis now."))
    print("guard created")
    show()


create() if sys.argv[1:] == ["create"] else show()
