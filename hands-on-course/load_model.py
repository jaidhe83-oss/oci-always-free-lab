import getpass
import oracledb

dsn = open("dsn.txt").read().strip()
con = oracledb.connect(user="ADMIN", password=getpass.getpass("Database password: "), dsn=dsn)

model = open("all_MiniLM_L12_v2.onnx", "rb").read()
print(f"model file: {len(model) // 1048576} MB, loading ...")
blob = con.createlob(oracledb.DB_TYPE_BLOB)
blob.write(model)

con.cursor().execute("""
  begin
    dbms_data_mining.import_onnx_model('MINILM', :m,
      json('{"function":"embedding", "embeddingOutput":"embedding",
             "input":{"input":["DATA"]}}'));
  end;""", m=blob)
print("model MINILM is inside the database")
