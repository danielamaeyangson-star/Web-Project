from abc import ABC, abstractmethod
from datetime import date

class Record(ABC):
    """Abstract base class for barangay records."""
    def __init__(self, record_id, name, item, record_date, status="Pending", notes="", owner_email=""):
        self.__record_id = self._text(record_id, "Record ID")
        self.__name = self._text(name, "Name")
        self.__item = self._text(item, "Service")
        self.__date = self._date(record_date)
        self.__status = self._status(status)
        self.__notes = str(notes).strip()
        self.__owner_email = str(owner_email).strip().lower()
    @staticmethod
    def _text(value, field):
        if not isinstance(value, str) or not value.strip(): raise ValueError(f"{field} cannot be empty.")
        return value.strip()
    @staticmethod
    def _date(value):
        try:
            return date.fromisoformat(value).isoformat()
        except (ValueError, TypeError): raise ValueError("Date must use YYYY-MM-DD format.")
    @staticmethod
    def _status(value):
        if value not in {"Pending", "Scheduled", "Approved", "Rejected", "Completed"}: raise ValueError("Invalid record status.")
        return value
    @property
    def record_id(self): return self.__record_id
    @property
    def name(self): return self.__name
    @name.setter
    def name(self, value): self.__name=self._text(value, "Name")
    @property
    def item(self): return self.__item
    @item.setter
    def item(self, value): self.__item=self._text(value, "Service")
    @property
    def date(self): return self.__date
    @date.setter
    def date(self, value): self.__date=self._date(value)
    @property
    def status(self): return self.__status
    @status.setter
    def status(self, value): self.__status=self._status(value)
    @property
    def notes(self): return self.__notes
    @notes.setter
    def notes(self, value): self.__notes=str(value).strip()
    @property
    def owner_email(self): return self.__owner_email
    @abstractmethod
    def get_type(self):
        """Return the concrete record type."""
        raise NotImplementedError
    def to_dict(self):
        """Convert this record to JSON-compatible data."""
        return {"id":self.record_id,"type":self.get_type(),"name":self.name,"item":self.item,"date":self.date,"status":self.status,"notes":self.notes,"owner_email":self.owner_email}

class Appointment(Record):
    """A resident appointment request."""
    def get_type(self): return "Appointment"

class ServiceRequest(Record):
    """A barangay document or service request."""
    def get_type(self): return "Service"
