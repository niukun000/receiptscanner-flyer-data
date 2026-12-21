import Foundation
import ReceiptParsing

let calendar = Calendar(identifier: .gregorian)
for path in CommandLine.arguments.dropFirst() {
    let data = try Data(contentsOf: URL(fileURLWithPath: path))
    let doc = try JSONDecoder().decode(FlyerDocument.self, from: data)
    let region = CostcoFlyerRegion(rawValue: doc.region)!
    precondition(FlyerValidator.validate(doc, expectedRegion: region, expectedChannel: "warehouse",
                                          expectedRetailer: "costco-ca", expectedCurrency: "CAD").isEmpty)
    var estimates = 0, facts = 0, excluded = 0
    for offer in doc.offers {
        for sku in offer.itemNumbers {
            let paid = offer.regularPriceCents ?? offer.salePriceCents ?? offer.discountCents!
            let line = PurchaseLine(lineId: sku, itemNumber: sku, needsReview: false, dateConfirmed: true,
                                    purchaseDay: offer.validFrom, paidCents: paid, hadDiscountAtPurchase: false,
                                    quantity: 1, isVoided: false, isClaimed: false, ignoredOfferIds: [])
            let hits = MatchingEngine.evaluate(line: line, flyerOffers: doc.offers, today: offer.validFrom, calendar: calendar)
            if offer.variableWeight == true {
                precondition(hits.isEmpty)
                excluded += 1
                continue
            }
            precondition(hits.count == 1 && hits[0].offerIds == [offer.offerId] && hits[0].validity == .active)
            if let sale = offer.salePriceCents {
                precondition(hits[0].kind == .estimatedSavings(cents: max(0, paid-sale)))
                estimates += 1
            } else {
                precondition(hits[0].kind == .discountOnlyFact(discountCents: offer.discountCents!))
                facts += 1
            }
        }
    }
    print(doc.region, doc.offers.count, "offers", estimates, "estimates", facts, "discount facts", excluded, "excluded")
}
