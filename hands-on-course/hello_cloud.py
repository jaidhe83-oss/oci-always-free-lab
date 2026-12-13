import oci

config = oci.config.from_file()          # reads .oci\config
identity = oci.identity.IdentityClient(config)
tenancy = config["tenancy"]

print("connected to region:", config["region"])
for c in identity.list_compartments(tenancy).data:
    if c.lifecycle_state == "ACTIVE":
        print("folder:", c.name)

db = oci.database.DatabaseClient(config)
for v in db.list_autonomous_db_versions(tenancy, db_workload="OLTP").data:
    print("database version", v.version, "| free:", v.is_free_tier_enabled)
