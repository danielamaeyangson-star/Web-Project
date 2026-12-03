import json, os
from models import Appointment, ServiceRequest
from exceptions import RecordNotFoundError, InvalidRecordError, DuplicateRecordError, FileOperationError

class RecordManager:
    """Service class hiding CRUD operations and JSON file processing."""
    def __init__(self, filename="data.json"):
        self.filename=filename; self.records=[]; self.accounts=[]
        try:
            self.load_records()
        except FileOperationError as error:
            # Preserve a damaged file for inspection, then start with a clean store.
            backup = self.filename + ".corrupt"
            try:
                if os.path.exists(self.filename):
                    if os.path.exists(backup): os.remove(backup)
                    os.replace(self.filename, backup)
                self.records=[]; self.accounts=[]; self.save_records()
                print(f"WARNING: {error}. Original data was preserved as {backup}.")
            except OSError as recovery_error:
                raise FileOperationError(f"Could not recover the data file: {recovery_error}") from recovery_error
    def add_record(self, record):
        """Create a record and prevent duplicate IDs."""
        if not isinstance(record,(Appointment,ServiceRequest)): raise InvalidRecordError("Invalid record type.")
        if self.find_record(record.record_id): raise DuplicateRecordError("Record ID already exists.")
        self.records.append(record); self.save_records(); return record
    def view_records(self, owner_email=None):
        """Read all records or records belonging to one resident."""
        return self.records.copy() if owner_email is None else [r for r in self.records if r.owner_email==owner_email.lower()]
    def find_record(self, record_id):
        """Find a record by its ID."""
        return next((r for r in self.records if r.record_id==record_id),None)
    def search_records(self, keyword, owner_email=None):
        """Search records using ID, name, service, date, or status."""
        keyword=keyword.strip().lower(); rows=self.view_records(owner_email)
        if not keyword: return rows
        return [r for r in rows if keyword in " ".join([r.record_id,r.name,r.item,r.date,r.status,r.notes,r.get_type()]).lower()]
    def update_record(self, record_id, name, item, record_date, status, notes, owner_email=None):
        """Update a resident-owned record after ownership validation."""
        r=self.find_record(record_id)
        if r is None or (owner_email and r.owner_email!=owner_email.lower()): raise RecordNotFoundError("Record not found.")
        r.name=name; r.item=item; r.date=record_date; r.status=status; r.notes=notes; self.save_records(); return r
    def update_status(self, record_id, status):
        """Update request status for authorized staff."""
        r=self.find_record(record_id)
        if r is None: raise RecordNotFoundError("Record not found.")
        r.status=status; self.save_records(); return r
    def delete_record(self, record_id, owner_email=None):
        """Delete a record after optional ownership validation."""
        r=self.find_record(record_id)
        if r is None or (owner_email and r.owner_email!=owner_email.lower()): raise RecordNotFoundError("Record not found.")
        self.records.remove(r); self.save_records(); return r
    def save_records(self):
        """Save records and accounts to JSON using a temporary file."""
        data={"records":[r.to_dict() for r in self.records],"accounts":self.accounts}; temp=self.filename+".tmp"
        try:
            with open(temp,"w",encoding="utf-8") as f: json.dump(data,f,indent=4)
            os.replace(temp,self.filename)
        except (OSError,TypeError,ValueError) as e: raise FileOperationError(f"Unable to save data: {e}") from e
    def load_records(self):
        """Load saved JSON; create an empty data file when absent."""
        if not os.path.exists(self.filename): self.records=[]; self.accounts=[]; self.save_records(); return
        try:
            with open(self.filename,"r",encoding="utf-8") as f: data=json.load(f)
            if not isinstance(data,dict): raise InvalidRecordError("Invalid JSON structure.")
            raw_records=data.get("records",[]); raw_accounts=data.get("accounts",[])
            if not isinstance(raw_records,list) or not isinstance(raw_accounts,list): raise InvalidRecordError("Records and accounts must be lists.")
            loaded=[]; used=set()
            for item in raw_records:
                if not isinstance(item,dict): raise InvalidRecordError("Invalid record data.")
                keys=("id","type","name","item","date","status")
                if not all(k in item for k in keys): raise InvalidRecordError("Incomplete record data.")
                cls={"Appointment":Appointment,"Service":ServiceRequest}.get(item["type"])
                if cls is None: raise InvalidRecordError("Unknown record type.")
                r=cls(item["id"],item["name"],item["item"],item["date"],item["status"],item.get("notes",""),item.get("owner_email",""))
                if r.record_id in used: raise DuplicateRecordError("Duplicate ID in data file.")
                used.add(r.record_id); loaded.append(r)
            for a in raw_accounts:
                if not isinstance(a,dict) or not all(k in a for k in ("name","email","address","password")): raise InvalidRecordError("Invalid account data.")
                a.setdefault("role","resident")
            self.records=loaded; self.accounts=raw_accounts
        except FileNotFoundError: self.records=[]; self.accounts=[]; self.save_records()
        except (json.JSONDecodeError,OSError,TypeError,ValueError,KeyError,InvalidRecordError,DuplicateRecordError) as e: raise FileOperationError(f"Unable to load data.json: {e}") from e
