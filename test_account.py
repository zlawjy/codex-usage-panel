import unittest
from account_read import sanitize_usage,sanitize_limits,sanitize_plan_type
class AccountTests(unittest.TestCase):
    def test_account_scope(self):
        x=sanitize_usage({'summary':{'lifetimeTokens':12345},'dailyUsageBuckets':[{'startDate':'2025-03-04','tokens':234},{'startDate':'invalid','tokens':23},{'startDate':'2025-03-05','tokens':None}],'accountId':'private','threadUsage':{'groups':[{'model':'x'}]}})
        self.assertEqual(x,{'lifetime':12345,'peak':None,'daily':{'2025-03-04':234}})
        self.assertNotIn('2025-03-05',x['daily'])
    def test_unreported_fields_are_unknown(self):
        self.assertEqual(sanitize_usage({}),{'lifetime':None,'peak':None,'daily':{}})
        self.assertEqual(sanitize_limits({'rateLimits':{'primary':{'usedPercent':50}}}),{})
    def test_codex_bucket_preferred(self):
        q=sanitize_limits({'rateLimits':{'primary':{'usedPercent':1,'windowDurationMins':10080}},'rateLimitsByLimitId':{'codex':{'secondary':{'usedPercent':32,'windowDurationMins':10080,'resetsAt':42}}}})
        self.assertEqual(q,{'week':{'used':32,'remaining':68,'reset':42}})
    def test_both_windows_reversed_and_no_local_addition(self):
        x=sanitize_limits({'rateLimits':{'primary':{'usedPercent':4,'windowDurationMins':10080,'resetsAt':12},'secondary':{'usedPercent':50,'windowDurationMins':300,'resetsAt':3}}})
        self.assertEqual((x['week']['used'],x['five']['used']),(4,50))
        y=sanitize_usage({'summary':{'lifetimeTokens':999},'dailyUsageBuckets':[],'threadUsage':{'groups':[{'totalTokens':123}]}})
        self.assertEqual(y,{'lifetime':999,'peak':None,'daily':{}})
    def test_explicit_known_plan_only(self):
        for val,label in [('plus','Plus'),('pro','Pro'),('prolite','Pro Lite'),('promax','Pro Max'),('unknown',None),(None,None),('made-up',None)]:
            self.assertEqual(sanitize_plan_type({'rateLimits':{'planType':val}}),label)
        self.assertEqual(sanitize_plan_type({'rateLimitsByLimitId':{'codex':{'planType':'prolite'}},'rateLimits':{'planType':'plus'}}),'Pro Lite')
    def test_plan_never_sets_window_limits(self):
        self.assertEqual(sanitize_limits({'rateLimits':{'planType':'pro'}}),{})
        self.assertEqual(sanitize_limits({'rateLimits':{'planType':'plus','primary':{'usedPercent':8,'windowDurationMins':10080,'resetsAt':20}}}),{'week':{'used':8,'remaining':92,'reset':20}})
        self.assertEqual(sanitize_limits({}),{})
if __name__=='__main__':unittest.main()
