class InsufficientCredits(Exception):
    def __init__(self, needed, balance):
        self.needed = needed
        self.balance = balance
        super().__init__(f"Not enough credits. Need {needed}, have {balance}.")
