create table customers (id number primary key, name varchar2(30));
create table orders (id number primary key, customer_id number references customers, item varchar2(30), status varchar2(10));
create json relational duality view customer_dv as
  customers @insert @update @delete
  { _id : id, name : name,
    orders : orders @insert @update @delete
      [ { orderId : id, item : item, status : status } ] };
