class PipelineStage:
    """Parent class of every pipeline stage."""

    name = "stage"

    def run(self, records):
        raise NotImplementedError("Each stage must define run()")