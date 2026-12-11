from models.checks import check_text


class Pond:
    def __init__(self, name, location, fish_species, pond_id=None):
        self._id = pond_id
        self._name = check_text(name, "name")
        self._location = check_text(location, "location")
        self._fish_species = check_text(fish_species, "fish_species")

    @property
    def name(self):
        return self._name

    @property
    def location(self):
        return self._location

    @property
    def fish_species(self):
        return self._fish_species

    def to_dict(self):
        return {
            "id": self._id,
            "name": self._name,
            "location": self._location,
            "fish_species": self._fish_species,
        }
