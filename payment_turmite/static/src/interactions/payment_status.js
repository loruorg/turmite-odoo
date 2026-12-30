import { patch } from "@web/core/utils/patch";
import { PaymentStatus } from "@payment/interactions/payment_status";

patch(PaymentStatus, {
    /**
     * Do not keep the customer on the status page until the network confirms the payment. The next
     * page says that the payment is not confirmed yet.
     *
     * @override
     */
    getFinalStates(providerCode) {
        const finalStates = super.getFinalStates(...arguments);
        if (providerCode === "turmite") {
            finalStates.add("pending");
        }
        return finalStates;
    },
});
