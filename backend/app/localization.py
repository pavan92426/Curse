"""Country / locale / currency catalog for deal localization."""

from dataclasses import dataclass


@dataclass(frozen=True)
class CountryProfile:
    code: str
    name: str
    currency: str
    locale: str
    sample_retailers: tuple[str, ...]


COUNTRIES: dict[str, CountryProfile] = {
    "US": CountryProfile("US", "United States", "USD", "en-US", ("Amazon", "Walmart", "Target", "Costco", "Best Buy")),
    "NO": CountryProfile("NO", "Norway", "NOK", "nb-NO", ("Rema 1000", "Kiwi", "Coop", "Elkjøp", "Komplett")),
    "GB": CountryProfile("GB", "United Kingdom", "GBP", "en-GB", ("Tesco", "Sainsbury's", "Argos", "Currys", "Amazon UK")),
    "DE": CountryProfile("DE", "Germany", "EUR", "de-DE", ("Amazon.de", "Lidl", "MediaMarkt", "REWE", "Otto")),
    "IN": CountryProfile("IN", "India", "INR", "en-IN", ("Flipkart", "Amazon India", "BigBasket", "Reliance Smart", "DMart")),
    "CA": CountryProfile("CA", "Canada", "CAD", "en-CA", ("Amazon.ca", "Walmart Canada", "Canadian Tire", "Loblaws", "Best Buy")),
    "AU": CountryProfile("AU", "Australia", "AUD", "en-AU", ("Woolworths", "Coles", "JB Hi-Fi", "Amazon Australia", "Bunnings")),
    "SE": CountryProfile("SE", "Sweden", "SEK", "sv-SE", ("ICA", "Coop", "Elgiganten", "Amazon.se", "Willys")),
}


def get_country(code: str) -> CountryProfile:
    return COUNTRIES.get(code.upper(), COUNTRIES["US"])
