import firebase_admin

from firebase_admin import firestore


from typing import List, Callable

class SettingsService:
    
    def __init__(self):
        self.db = firestore.client()
        self.banned_items_ref = self.db.collection('settings').document('banned_items')
        
        # Separate listeners for brands and softwares
        self._brands_listeners = []
        self._softwares_listeners = []
        self._watch = None
        
        
    
    def get_banned_brands(self) -> List[str]:
        """Get all banned brands from Firestore"""
        try:
            doc = self.banned_items_ref.get()
            if doc.exists:
                data = doc.to_dict()
                return data.get('banned_brands', [])
            return []
        except Exception as e:
            print(f"Error getting banned brands: {e}")
            raise e



    def get_banned_softwares(self) -> List[str]:
        """Get all banned editing softwares from Firestore"""
        try:
            doc = self.banned_items_ref.get()
            if doc.exists:
                data = doc.to_dict()
                return data.get('banned_editing_softwares', [])
            return []
        except Exception as e:
            print(f"Error getting banned softwares: {e}")
            raise e



    def add_banned_brands(self, new_brands: List[str]) -> List[str]:
        """Completely replace the banned brands list (removes old ones)"""
        try:
            if not isinstance(new_brands, list):
                raise ValueError("Input must be a list of brands")
            
            # Clean, normalize, and deduplicate
            cleaned_brands = []
            seen_brands = set()

            for brand in new_brands:
                if not isinstance(brand, str):
                    continue
                    
                cleaned_brand = brand.strip().lower()
                if cleaned_brand and cleaned_brand not in seen_brands:
                    cleaned_brands.append(cleaned_brand)
                    seen_brands.add(cleaned_brand)
            
            # Replace the entire array
            self.banned_items_ref.update({
                'banned_brands': cleaned_brands
            })
            
            print(f"Replaced banned brands with: {cleaned_brands}")
            return cleaned_brands
            
        except Exception as e:
            print(f"Error replacing banned brands: {e}")
            raise e



    def add_banned_softwares(self, new_softwares: List[str]) -> List[str]:
        """Completely replace the banned softwares list (removes old ones)"""
        try:
            if not isinstance(new_softwares, list):
                raise ValueError("Input must be a list of software names")
            
            # Clean, normalize, and deduplicate
            cleaned_softwares = []
            seen_softwares = set()

            for software in new_softwares:
                if not isinstance(software, str):
                    continue
                    
                cleaned_software = software.strip().lower()
                if cleaned_software and cleaned_software not in seen_softwares:
                    cleaned_softwares.append(cleaned_software)
                    seen_softwares.add(cleaned_software)
            
            # Replace the entire array
            self.banned_items_ref.update({
                'banned_editing_softwares': cleaned_softwares
            })
            
            print(f"Replaced banned softwares with: {cleaned_softwares}")
            return cleaned_softwares
            
        except Exception as e:
            print(f"Error replacing banned softwares: {e}")
            raise e



    def add_brands_listener(self, callback: Callable[[List[str]], None]):
        """Add a callback to be notified when banned brands change"""
        self._brands_listeners.append(callback)
       
       
        
    def remove_brands_listener(self, callback: Callable[[List[str]], None]):
        """Remove a brands change listener"""
        if callback in self._brands_listeners:
            self._brands_listeners.remove(callback)
      
     # New software listeners
    
    
    
    def add_softwares_listener(self, callback: Callable[[List[str]], None]):
        """Add a callback to be notified when banned softwares change"""
        self._softwares_listeners.append(callback)
    
    
        
    def remove_softwares_listener(self, callback: Callable[[List[str]], None]):
        """Remove a softwares change listener"""
        if callback in self._softwares_listeners:
            self._softwares_listeners.remove(callback)  
    
    
     
    def start_realtime_updates(self):
        """Start listening for real-time updates for both brands and softwares"""
        if self._watch:
            return  # Already listening
            
        def on_snapshot(doc_snapshot, changes, read_time):
            for doc in doc_snapshot:
                if doc.exists:
                    data = doc.to_dict()
                    
                    # Notify brands listeners
                    banned_brands = data.get('banned_brands', [])
                    for listener in self._brands_listeners:
                        try:
                            listener(banned_brands)
                        except Exception as e:
                            print(f"Error in brands listener: {e}")
                    
                    # Notify softwares listeners
                    banned_softwares = data.get('banned_editing_softwares', [])
                    for listener in self._softwares_listeners:
                        try:
                            listener(banned_softwares)
                        except Exception as e:
                            print(f"Error in softwares listener: {e}")
        
        self._watch = self.banned_items_ref.on_snapshot(on_snapshot)
     
     
        
    def stop_realtime_updates(self):
        """Stop real-time updates"""
        if self._watch:
            self._watch.unsubscribe()
            self._watch = None

# Initialize the service
settings_service = SettingsService()