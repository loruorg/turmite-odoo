import { patch } from "@web/core/utils/patch";
import { PaymentPostProcessing } from "@payment/interactions/post_processing";

patch(PaymentPostProcessing, {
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
