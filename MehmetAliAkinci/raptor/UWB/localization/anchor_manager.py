import json
from pathlib import Path
from .coordinate_system import load_config

class AnchorManager:
    def __init__(self,path,audit_path=None):
        self.path=Path(path); self.config=load_config(path); self.audit_path=audit_path
        self.signature=self.path.stat().st_mtime_ns
    def reload(self):
        signature=self.path.stat().st_mtime_ns
        if signature==self.signature: return False
        candidate=load_config(self.path)  # Validate before replacing current state.
        if self.audit_path:
            with open(self.audit_path,'a',encoding='utf-8') as f:
                f.write(json.dumps({'previous':self.config['version'],'new':candidate})+'\n')
        self.config=candidate; self.signature=signature
        return True
