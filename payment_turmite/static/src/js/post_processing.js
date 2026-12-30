/** @odoo-module **/

import paymentPostProcessing from "@payment/js/post_processing";

paymentPostProcessing.include({
    /**
     * Do not keep the customer on the status page until the network confirms the payment. The next
     * page says that the payment is not confirmed yet.
     *
     * @override
     */
    _getFinalStates(providerCode) {
        const finalStates = this._super(...arguments);
        if (providerCode === "turmite") {
            finalStates.add("pending");
        }
        return finalStates;
    },
});
